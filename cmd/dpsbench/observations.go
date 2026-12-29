package main

import (
	"context"
	"encoding/json"
	"errors"
	"math"

	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/keys"
)

type state struct {
	Slot         int             `json:"slot"`
	Source       string          `json:"source"`
	Kind         string          `json:"kind"`
	Scale        string          `json:"scale"`
	Element      string          `json:"element"`
	Reaction     string          `json:"reaction"`
	Ratio        float64         `json:"ratio"`
	Flat         float64         `json:"flat"`
	Attack       float64         `json:"attack"`
	BaseAttack   float64         `json:"baseAttack"`
	HP           float64         `json:"hp"`
	BaseHP       float64         `json:"baseHp"`
	Def          float64         `json:"def"`
	BaseDef      float64         `json:"baseDef"`
	EM           float64         `json:"em"`
	FlatEMRatio  float64         `json:"flatEmRatio"`
	CatalyzeEM   float64         `json:"catalyzeEm"`
	CatalyzeBase float64         `json:"catalyzeBase"`
	CR           float64         `json:"cr"`
	CD           float64         `json:"cd"`
	Bonus        float64         `json:"bonus"`
	Amp          float64         `json:"amp"`
	Factors      info.HitFactors `json:"factors"`
	Replay       bool            `json:"replay"`
}

type hit struct {
	state
	Count     int                `json:"count"`
	Expected  float64            `json:"expected"`
	Modifiers []info.AppliedStat `json:"modifiers"`
}

type impact struct {
	Order    int `json:"order"`
	Frame    int `json:"frame"`
	Snapshot int `json:"snapshot"`
	Group    int `json:"group"`
}

type energy struct {
	Bursts   float64 `json:"bursts"`
	Success  float64 `json:"success"`
	Wait     float64 `json:"wait"`
	Cooldown float64 `json:"cooldown"`
}

type observation struct {
	start, end int
	Hits       []hit      `json:"hits"`
	Timeline   []impact   `json:"timeline"`
	Recharge   [4]float64 `json:"recharge"`
	Truncated  bool       `json:"truncated"`
	hitBytes   int
	groups     map[struct {
		state
		Mods string
	}]int
}

// Replay the same sample from frame zero to preserve snapshots, energy,
// reaction auras and effects cast before the selected interval.
func traceRotation(ctx context.Context, config, anchor string, seed int64, selected rotation, o *observation) error {
	o.start, o.end = selected.Start, selected.End
	r, err := trial(request{Config: config, N: 1, Seed: seed + int64(selected.Sample-1), Cycles: anchor, board: o, ctx: ctx})
	if err != nil {
		return err
	}
	for _, window := range r.Cycles {
		if window.Start == selected.Start && window.End == selected.End && window.Moves == selected.Moves &&
			math.Abs(window.Damage-selected.Damage) < 0.001 && len(o.Timeline) > 0 {
			return nil
		}
	}
	return errors.New("rotation replay diverged")
}

func (o *observation) observe(c *core.Core, sample int) {
	for _, ch := range c.Player.Chars() {
		ch.TraceModifiers = true
	}
	if sample == 0 {
		o.groups = make(map[struct {
			state
			Mods string
		}]int)
	}
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		// Damage resolves during the tick, before the end-of-pass callback.
		if o.end > 0 && (c.F <= o.start || c.F > o.end) {
			return
		}
		a := args[1].(*info.AttackEvent)
		ai, s, d := a.Info, a.Snapshot.Stats, args[2].(float64)
		if ai.SourceIsSim || ai.ActorIndex < 0 || ai.ActorIndex >= 4 || d <= 0 {
			return
		}
		o.Recharge[ai.ActorIndex] = max(o.Recharge[ai.ActorIndex], s[attributes.ER])
		if o.Truncated {
			return
		}
		st := state{
			Slot: ai.ActorIndex, Source: ai.Abil, Kind: kind(ai.AttackTag), Element: ai.Element.String(), Scale: multiplierStat(ai),
			Ratio: ai.Mult * (1 + ai.BaseDmgBonus), Flat: ai.FlatDmg, Attack: s.TotalATK(), BaseAttack: s[attributes.BaseATK],
			HP: s.MaxHP(), BaseHP: s[attributes.BaseHP], Def: s.TotalDEF(), BaseDef: s[attributes.BaseDEF],
			EM: s[attributes.EM], CR: a.CritBeforeClamp, CD: s[attributes.CD], Bonus: s[attributes.DmgP],
		}
		if e := attributes.EleToDmgP(ai.Element); e != attributes.NoStat {
			st.Bonus += s[e]
		}
		if ai.Amped {
			st.Amp = ai.AmpMult
			st.Reaction = string(ai.AmpType)
		}
		if ai.Catalyzed {
			st.Reaction = string(ai.CatalyzedType)
			st.CatalyzeEM = a.CatalyzeEM
			ratio := 1.15
			if ai.CatalyzedType == info.ReactionTypeSpread {
				ratio = 1.25
			}
			st.CatalyzeBase = ratio * combat.CalcReactionBaseDmg(c.Player.ByIndex(ai.ActorIndex).Base.Level)
		}
		st.FlatEMRatio = ai.FlatEMRatio
		if ai.AttackTag.IsReaction() {
			st.Reaction = ai.Abil
		}
		if a.Factors != nil {
			// These skills calculate their HP term before queuing damage.
			// Restrict reconstruction to the known pure HP attacks in these
			// presets. Other flat damage can belong to a different character.
			if st.Scale == "flat" && st.HP > 0 && ai.Element == attributes.Hydro && st.Flat > 0 &&
				(st.Kind == "skill" || st.Kind == "burst" || st.Kind == "charged") {
				switch c.Player.ByIndex(ai.ActorIndex).Base.Key {
				case keys.Yelan, keys.Neuvillette, keys.Furina:
					st.Scale, st.Ratio, st.Flat = "hp", st.Flat/st.HP, 0
				}
			}
			st.Factors = *a.Factors
			if factor := a.Snapshot.ReactionFactor; factor > 0 && ai.AttackTag.IsReaction() && !ai.Amped {
				st.Scale, st.Ratio, st.Flat, st.Bonus = "transform", st.Flat/factor, 0, 0
				st.Factors.ReactionBonus = factor - 1 - 16*st.EM/(2000+st.EM)
			}
			st.Replay = !ai.HitWeakPoint && st.Ratio > 0
			if !ai.HitWeakPoint {
				if args[3].(bool) {
					d /= 1 + st.CD
				}
				d *= 1 + math.Max(0, math.Min(1, st.CR))*st.CD
			}
		}
		mods, _ := json.Marshal(a.Snapshot.Modifiers)
		k := struct {
			state
			Mods string
		}{st, string(mods)}
		idx, ok := o.groups[k]
		if !ok {
			// Dynamic buffs can produce thousands of distinct, compact states.
			// Reserve 2 MiB of the 16 MiB reply for the timeline and diagnostics,
			// and room in each group for a growing count and summed damage.
			h := hit{state: st, Modifiers: append([]info.AppliedStat{}, a.Snapshot.Modifiers...)}
			encoded, err := json.Marshal(h)
			o.hitBytes += len(encoded) + 48
			if err != nil || o.hitBytes > 14<<20 {
				o.Truncated = true
				return
			}
			idx = len(o.Hits)
			o.groups[k] = idx
			o.Hits = append(o.Hits, h)
		}
		o.Hits[idx].Count++
		o.Hits[idx].Expected += d
		if sample == 0 {
			o.Timeline = append(o.Timeline, impact{Order: len(o.Timeline), Frame: c.F, Snapshot: a.Snapshot.SourceFrame, Group: idx})
		}
	}, "team-hit-observer")
}

func energyOf(run *result, p preset) (out [4]energy) {
	for _, row := range run.Schedule {
		for i, s := range row {
			n := 0
			wait := 0
			for _, a := range s.Inputs {
				if a.Action == "burst" {
					n++
				}
			}
			for _, b := range s.Blocked {
				switch b.Reason {
				case action.InsufficientEnergy.String():
					wait += b.End - b.Start
				case action.BurstCD.String(), action.SkillCD.String():
					out[i].Cooldown += float64(b.End-b.Start) / 60
				}
			}
			out[i].Wait += float64(wait) / 60
			out[i].Bursts += float64(n)
			// A blocked cast in another slot can also cause this character to miss a burst.
			if n >= p.Planned[i] && wait <= 60 {
				out[i].Success++
			}
		}
	}
	for i := range out {
		n := float64(run.N)
		out[i].Wait /= n
		out[i].Cooldown /= n
		out[i].Bursts /= n
		out[i].Success /= n
	}
	return
}
