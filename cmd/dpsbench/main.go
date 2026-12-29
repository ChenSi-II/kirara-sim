// Command dpsbench runs a stream of independent GCSL trials over stdin/stdout.
// It uses the same core, parser and evaluator as the regular simulation worker.
// The default protocol is local JSON Lines. The separate dashboard modes
// accept fixed team presets on stdin or via a loopback HTTP listener.
package main

import (
	"bufio"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"math"
	"os"
	"strings"

	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/enemy"
	"github.com/genshinsim/gcsim/pkg/gcs/ast"
	"github.com/genshinsim/gcsim/pkg/gcs/eval"
	"github.com/genshinsim/gcsim/pkg/gcs/parser"
	"github.com/genshinsim/gcsim/pkg/simulation"
	"github.com/genshinsim/gcsim/pkg/stats"
)

type request struct {
	board     *observation
	ctx       context.Context
	Config    string `json:"config"`
	N         int    `json:"n"`
	Seed      int64  `json:"seed"`
	Goal      string `json:"goal"`
	Focus     int    `json:"focus"`
	Detail    bool   `json:"detail"`
	PerMember bool   `json:"perMember"`
	Profile   bool   `json:"profile"`
	Timing    bool   `json:"timing"`
	Schedule  bool   `json:"schedule"`
	Cycles    string `json:"cycles"`
	Supply    bool   `json:"supply"`
}

type member struct {
	Damage       float64            `json:"damage"`
	Excess       float64            `json:"overflow"`
	Rate         float64            `json:"rate"`
	CritDMG      float64            `json:"critDamage"`
	Critable     float64            `json:"critable"`
	Bursts       int                `json:"bursts"`
	Early        int                `json:"early"`
	Skills       int                `json:"skills"`
	Normals      int                `json:"normals"`
	Charges      int                `json:"charges"`
	Aims         int                `json:"aims"`
	PlungeInputs int                `json:"plungeInputs"`
	Field        int                `json:"fieldFrames"`
	DPSValues    []float64          `json:"dpsValues,omitempty"`
	FieldValues  []int              `json:"fieldValues,omitempty"`
	Plunges      int                `json:"plunges"`
	Sources      map[string]float64 `json:"sources,omitempty"`
}

// Executed inputs are read from the existing action collector after each
// simulation finishes. These timestamps include the real time between
// inputs. They are not nominal animation lengths.
type schedule struct {
	Inputs  []stats.ActionEvent        `json:"inputs"`
	Blocked []stats.ActionFailInterval `json:"blocked"`
}

type result struct {
	Cycles        []rotation     `json:"cycles,omitempty"`
	Supply        []*supplyRow   `json:"supply,omitempty"`
	Schedule      [][4]schedule  `json:"schedule,omitempty"`
	N             int            `json:"n"`
	Mean          float64        `json:"mean"`
	SD            float64        `json:"sd"`
	Members       [4]member      `json:"members"`
	Hits          int            `json:"hits"`
	Eligible      int            `json:"eligible"`
	Success       int            `json:"success"`
	ReactedDamage float64        `json:"reactedDamage"`
	KeyDamage     float64        `json:"keyDamage"`
	Rite          int            `json:"rites"`
	RiteFrames    int            `json:"riteFrames"`
	Wait          map[string]int `json:"wait"`
	Reactions     map[string]int `json:"reactions"`
	Values        []float64      `json:"values,omitempty"`
	Trace         *trace         `json:"trace,omitempty"`
	Profile       *profile       `json:"profile,omitempty"`
	Windows       [][]*visit     `json:"windows,omitempty"`
}

func (q request) matches(a *info.AttackEvent) bool {
	if a.Info.SourceIsSim || a.Info.ActorIndex != q.Focus {
		return false
	}
	switch q.Goal {
	case "melt":
		return a.Info.Element == attributes.Cryo && strings.HasPrefix(a.Info.Abil, "Frostflake Arrow")
	case "vaporize":
		return a.Info.Element == attributes.Pyro && a.Info.Abil == "Charge Attack"
	case "plunge-vape":
		return a.Info.Element == attributes.Pyro && a.Info.AttackTag == attacks.AttackTagPlunge && !strings.Contains(a.Info.Abil, "Collision")
	case "aggravate":
		return a.Info.Element == attributes.Electro && !a.Info.AttackTag.IsReaction()
	case "freeze":
		return a.Info.Element == attributes.Cryo && !a.Info.AttackTag.IsReaction()
	}
	return false
}

// observe tracks the input attack pointer, not time or skill name: two
// simultaneous attacks may share both but have different application ICDs.
func (r *result) observe(c *core.Core, q request, frames int) {
	const key = "dpsbench"
	// Credit the active character until the next swap (or the time limit).
	// This also works for opening setups and for rotations ending mid-action.
	r.Members[c.Player.Active()].Field += frames
	c.Events.Subscribe(event.OnCharacterSwap, func(args ...any) {
		remaining := frames - min(frames, max(0, c.F))
		r.Members[args[0].(int)].Field -= remaining
		r.Members[args[1].(int)].Field += remaining
	}, key)
	c.Events.Subscribe(event.OnActionExec, func(args ...any) {
		switch args[1].(action.Action) {
		case action.ActionAttack:
			r.Members[args[0].(int)].Normals++
		case action.ActionCharge:
			r.Members[args[0].(int)].Charges++
		case action.ActionAim:
			r.Members[args[0].(int)].Aims++
		case action.ActionHighPlunge, action.ActionLowPlunge:
			r.Members[args[0].(int)].PlungeInputs++
		}
		if c.F < frames/2 && args[1].(action.Action) == action.ActionBurst {
			r.Members[args[0].(int)].Early++
		}
	}, key)
	active := make(map[*info.AttackEvent]bool)
	if q.Goal == "freeze" {
		c.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
			a := args[1].(*info.AttackEvent)
			if q.matches(a) {
				e := args[0].(*enemy.Enemy)
				active[a] = e.GetAuraDurability(info.ReactionModKeyFrozen) > info.ZeroDur
			}
		}, key)
	} else if q.Goal != "" {
		c.Events.Subscribe(event.OnElementApplied, func(args ...any) {
			a := args[1].(*info.AttackEvent)
			if q.matches(a) {
				active[a] = true
			}
		}, key)
	}
	lastEnd := 0
	c.Events.Subscribe(event.OnMajorRite, func(_ ...any) {
		r.Rite++
		until := min(c.F+30*60, frames)
		r.RiteFrames += max(0, until-max(c.F, lastEnd))
		lastEnd = until
	}, key)
	if q.Detail {
		for evt, label := range map[event.Event]string{
			event.OnVaporize: "vaporize", event.OnMelt: "melt", event.OnFrozen: "freeze",
			event.OnAggravate: "aggravate", event.OnSpread: "spread", event.OnOverload: "overload",
			event.OnElectroCharged: "electrocharged", event.OnBloom: "bloom",
			event.OnStellarConduct: "stellar", event.OnSuperconduct: "superconduct",
			event.OnLunarCrystallize: "lunarcrystallize", event.OnSwirlHydro: "swirlHydro",
			event.OnSwirlCryo: "swirlCryo", event.OnSwirlPyro: "swirlPyro", event.OnSwirlElectro: "swirlElectro",
		} {
			c.Events.Subscribe(evt, func(_ ...any) { r.Reactions[label]++ }, key)
		}
	}
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if a.Info.SourceIsSim || a.Info.ActorIndex < 0 || a.Info.ActorIndex >= 4 {
			return
		}
		was, found := active[a]
		if found {
			delete(active, a)
		}
		dmg := args[2].(float64)
		if dmg <= 0 {
			return
		}
		m := &r.Members[a.Info.ActorIndex]
		m.Damage += dmg
		if !a.Info.HitWeakPoint && (!a.Info.AttackTag.IsReaction() || a.Info.AttackTag.IsDirect()) {
			m.Excess += dmg * max(a.CritBeforeClamp-1, 0)
			m.Rate += dmg * a.CritBeforeClamp
			m.CritDMG += dmg * a.Snapshot.Stats[attributes.CD]
			m.Critable += dmg
		}
		if q.Detail {
			m.Sources[a.Info.Abil] += dmg
		}
		if a.Info.AttackTag == attacks.AttackTagPlunge && !strings.Contains(a.Info.Abil, "Collision") {
			m.Plunges++
		}
		if !q.matches(a) {
			return
		}
		r.Hits++
		r.KeyDamage += dmg
		if !found {
			return
		}
		r.Eligible++
		ok := false
		switch q.Goal {
		case "freeze":
			ok = was
		case "aggravate":
			ok = a.Info.Catalyzed && a.Info.CatalyzedType == info.ReactionTypeAggravate
		case "melt":
			ok = a.Info.Amped && a.Info.AmpType == info.ReactionTypeMelt
		case "vaporize", "plunge-vape":
			ok = a.Info.Amped && a.Info.AmpType == info.ReactionTypeVaporize
		}
		if ok {
			r.Success++
			r.ReactedDamage += dmg
		}
	}, key)
}

func trial(q request) (out *result, err error) {
	defer func() {
		if v := recover(); v != nil {
			err = fmt.Errorf("simulation panic: %v", v)
		}
	}()
	if q.N < 1 || q.N > 10000 || q.Focus < 0 || q.Focus >= 4 {
		return nil, errors.New("invalid sample count or focus")
	}
	f := ast.NewFile()
	conf, program, err := parser.New(f, q.Config).Parse()
	if err != nil {
		return nil, err
	}
	if len(conf.Errors) > 0 {
		return nil, fmt.Errorf("parse: %v", conf.Errors)
	}
	if len(conf.Characters) != 4 || len(conf.Targets) != 1 || conf.Settings.Duration < 1 || conf.Settings.Duration > 600 || conf.Settings.DamageMode || conf.Settings.IgnoreBurstEnergy {
		return nil, errors.New("expected four members, one target and fixed duration with energy enabled")
	}
	conf.Settings.CollectStats = []string{"action"}
	out = &result{N: q.N, Wait: make(map[string]int), Reactions: make(map[string]int)}
	if q.Profile {
		out.Profile = newProfile()
	}
	if q.Detail {
		out.Trace = &trace{Extras: make(map[string]int)}
		for i := range out.Members {
			out.Members[i].Sources = make(map[string]float64)
		}
	}
	var m2 float64
	for i := range q.N {
		if q.ctx != nil && q.ctx.Err() != nil {
			return nil, q.ctx.Err()
		}
		cfg := conf.Copy()
		c, err := simulation.NewCore(q.Seed+int64(i), false, cfg)
		if err != nil {
			return nil, err
		}
		evaluator, err := eval.NewEvaluator(f, program.Copy(), c)
		if err != nil {
			return nil, err
		}
		s, err := simulation.New(cfg, evaluator, c)
		if err != nil {
			return nil, err
		}
		var beforeDamage [4]float64
		var beforeField [4]int
		if q.PerMember {
			for j := range out.Members {
				beforeDamage[j] = out.Members[j].Damage
				beforeField[j] = out.Members[j].Field
			}
		}
		out.observe(c, q, int(conf.Settings.Duration*60))
		if q.Cycles != "" {
			out.observeCycles(c, evaluator, i, q.Cycles)
		}
		if q.board != nil {
			q.board.observe(c, i)
		}
		if q.Detail {
			out.Trace.observe(c, i == 0)
		}
		var finish func()
		if q.Profile {
			finish = out.Profile.observe(c, i == 0)
		}
		if q.Timing {
			out.observeVisits(c, q.Focus)
		}
		if q.Supply {
			out.observeSupply(c)
		}
		sample, err := s.Run()
		if err != nil {
			return nil, err
		}
		if finish != nil {
			finish()
		}
		if sample.Duration != int(conf.Settings.Duration*60) || sample.DPS <= 0 || math.IsNaN(sample.DPS) || math.IsInf(sample.DPS, 0) {
			return nil, fmt.Errorf("invalid sample: %d frames %g DPS", sample.Duration, sample.DPS)
		}
		delta := sample.DPS - out.Mean
		out.Mean += delta / float64(i+1)
		m2 += delta * (sample.DPS - out.Mean)
		if q.Detail {
			out.Values = append(out.Values, sample.DPS)
		}
		if q.Schedule {
			var row [4]schedule
			for j, ch := range sample.Characters {
				row[j] = schedule{Inputs: ch.ActionEvents, Blocked: ch.FailedActions}
			}
			out.Schedule = append(out.Schedule, row)
		}
		for j, ch := range sample.Characters {
			if q.PerMember {
				m := &out.Members[j]
				m.DPSValues = append(m.DPSValues, (m.Damage-beforeDamage[j])*60/float64(sample.Duration))
				m.FieldValues = append(m.FieldValues, m.Field-beforeField[j])
			}
			for _, a := range ch.ActionEvents {
				switch a.Action {
				case "burst":
					out.Members[j].Bursts++
				case "skill":
					out.Members[j].Skills++
				}
			}
			for _, a := range ch.FailedActions {
				out.Wait[a.Reason] += a.End - a.Start
			}
		}
	}
	if q.N > 1 {
		out.SD = math.Sqrt(m2 / float64(q.N-1))
	}
	return out, nil
}

func main() {
	if len(os.Args) > 1 && boardMain(os.Args[1]) {
		return
	}
	sc := bufio.NewScanner(os.Stdin)
	sc.Buffer(make([]byte, 65536), 1024*1024)
	enc := json.NewEncoder(os.Stdout)
	for sc.Scan() {
		var q request
		err := json.Unmarshal(sc.Bytes(), &q)
		var res *result
		if err == nil {
			res, err = trial(q)
		}
		if err != nil {
			err = enc.Encode(map[string]string{"error": err.Error()})
		} else {
			err = enc.Encode(res)
		}
		if err != nil {
			fmt.Fprintln(os.Stderr, err)
			os.Exit(1)
		}
	}
	if err := sc.Err(); err != nil {
		fmt.Fprintln(os.Stderr, err)
		os.Exit(1)
	}
}
