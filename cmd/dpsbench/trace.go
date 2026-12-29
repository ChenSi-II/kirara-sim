package main

import (
	"fmt"
	"math"
	"strings"

	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
)

type hutaoTrace struct {
	Enabled   bool       `json:"enabled"`
	Windows   int        `json:"windows"`
	Charges   int        `json:"charges"`
	OffWindow int        `json:"offWindow"`
	Shadows   [3][4]int  `json:"shadows"`
	Hits      [4]int     `json:"hits"`
	Vaped     [4]int     `json:"vaped"`
	FullVapes [3]int     `json:"fullVapes"`
	Damage    [4]float64 `json:"damage"`
}

type combo struct {
	Seals  [5]int  `json:"seals"`
	Burst  [5]int  `json:"burst"`
	Hits   int     `json:"hits"`
	Vaped  int     `json:"vaped"`
	Melted int     `json:"melted"`
	During int     `json:"during"`
	Damage float64 `json:"damage"`
}

type yanfei struct {
	Groups     map[string]*combo `json:"groups"`
	Bursts     int               `json:"bursts"`
	Skills     int               `json:"skills"`
	DoubleCast int               `json:"doubleCast"`
	DoubleHit  int               `json:"doubleHit"`
	FollowUp   int               `json:"followUp"`
	FollowVape int               `json:"followVape"`
}

// A trace contains the first 35 s of the first sample, plus totals across
// every sample. Event tuples use [frame, slot, action, seals, inBurst] for
// inputs, [frame, slot, hit, damage, reaction] for projectile impacts.
type trace struct {
	HuTao         *hutaoTrace    `json:"hutao,omitempty"`
	Drops         []int          `json:"drops"`
	ParticleCount int            `json:"particleCount"`
	Yanfei        *yanfei        `json:"yanfei,omitempty"`
	Events        [][]any        `json:"events"`
	Extras        map[string]int `json:"extra"`
}

func (r *trace) observe(c *core.Core, first bool) {
	const key = "dpstrace"
	focus := c.Player.Chars()[0]
	isYanfei := focus.Base.Key == keys.Yanfei
	if isYanfei && first {
		r.Yanfei = &yanfei{Groups: make(map[string]*combo)}
	}
	y := r.Yanfei
	isHuTao := focus.Base.Key == keys.HuTao
	if isHuTao && first {
		r.HuTao = &hutaoTrace{Enabled: focus.Base.Cons > 0 && focus.MinorRite}
	}
	c.Events.Subscribe(event.OnParticleReceived, func(args ...any) {
		p := args[0].(character.Particle)
		if p.Source != "drop" || p.Ele != attributes.NoElement {
			return
		}
		if p.Num != 1 {
			panic("expected one neutral particle")
		}
		r.ParticleCount++
		if first {
			r.Drops = append(r.Drops, c.F)
		}
	}, key)
	h := r.HuTao
	var shadows, slotIndex int
	var infused bool
	if isHuTao {
		// OnChargeAttack is emitted before skill execution, while the
		// shadow counter still has its true pre-spend value.
		c.Events.Subscribe(event.OnChargeAttack, func(args ...any) {
			if c.Player.Active() != 0 {
				return
			}
			infused = focus.StatModIsActive("paramita")
			if !infused {
				h.OffWindow++
				return
			}
			h.Charges++
			prev, _ := focus.Condition([]string{"paramita-charges"})
			count, _ := focus.Condition([]string{"shadows"})
			slotIndex = min(prev.(int), 3)
			shadows = count.(int)
			if slotIndex < 3 {
				h.Shadows[slotIndex][shadows]++
			}
		}, key)
	}
	var recent *combo
	var normals, casts, hits int
	var prefix string
	var second, afterSecond bool
	active := func() bool { return focus.StatusIsActive("yanfei-q") }
	for evt, label := range map[event.Event]string{
		event.OnBurning: "burning", event.OnShatter: "shatter", event.OnStellarSwirl: "stellarSwirl",
	} {
		c.Events.Subscribe(evt, func(_ ...any) { r.Extras[label]++ }, key)
	}
	c.Events.Subscribe(event.OnActionExec, func(args ...any) {
		slot, act := args[0].(int), args[1].(action.Action)
		if act == action.ActionSwap {
			prefix, normals, second = "", 0, false
			return
		}
		seals := -1
		q := false
		if isHuTao && slot == 0 {
			if act == action.ActionSkill {
				h.Windows++
			}
			if act == action.ActionCharge && infused {
				seals = shadows
				q = true
			}
		}
		if isYanfei && slot == 0 {
			q = active()
			switch act {
			case action.ActionBurst:
				y.Bursts++
				prefix, normals, casts, hits, second = "Q", 0, 0, 0, false
			case action.ActionSkill:
				y.Skills++
				prefix, normals = "E", 0
				if q {
					casts++
					if casts == 2 {
						y.DoubleCast++
					}
				}
				second = q && casts == 2
			case action.ActionAttack:
				normals++
			case action.ActionCharge:
				// The cast has selected its multiplier. Yanfei clears the
				// seals one frame later, even when a projectile is in flight.
				value, err := focus.Condition([]string{"seal-count"})
				if err != nil {
					panic(err)
				}
				seals = value.(int)
				name := prefix
				if normals > 1 {
					name += fmt.Sprint(normals)
				}
				if normals > 0 {
					name += "A"
				}
				name += "Z"
				if y.Groups[name] == nil {
					y.Groups[name] = &combo{}
				}
				recent = y.Groups[name]
				recent.Seals[seals]++
				if q {
					recent.Burst[seals]++
				}
				afterSecond = second && q
				prefix, normals, second = "", 0, false
			}
		}
		if first && c.F < 35*60 {
			label := act.String()
			if act == action.ActionSkill && args[2].(map[string]int)["hold"] == 1 {
				label = "hold"
			}
			r.Events = append(r.Events, []any{c.F, slot, label, seals, q})
		}
	}, key)
	if !isYanfei && !isHuTao {
		return
	}
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if a.Info.SourceIsSim || a.Info.ActorIndex != 0 {
			return
		}
		amount := args[2].(float64)
		if amount <= 0 {
			return
		}
		label := ""
		rx := ""
		if a.Info.Amped {
			switch a.Info.AmpType {
			case info.ReactionTypeVaporize:
				rx = "vape"
			case info.ReactionTypeMelt:
				rx = "melt"
			}
		}
		if isHuTao {
			if a.Info.Abil != "Charge Attack" {
				return
			}
			if infused && a.Info.Element == attributes.Pyro {
				h.Hits[slotIndex]++
				h.Damage[slotIndex] += amount
				if rx == "vape" {
					h.Vaped[slotIndex]++
					if slotIndex < 3 && shadows == len(h.Shadows[slotIndex])-1 {
						h.FullVapes[slotIndex]++
					}
				}
			}
			if first && c.F < 35*60 {
				r.Events = append(r.Events, []any{c.F, 0, "hitZ", math.Round(amount), rx})
			}
			return
		}
		switch a.Info.Abil {
		case "Charge Attack":
			// Single target. The next manual charge cannot start before
			// this one lands. Blazing Eye has a distinct ability name.
			if recent == nil {
				panic("charge hit without a cast")
			}
			recent.Hits++
			recent.Damage += amount
			if rx == "vape" {
				recent.Vaped++
			}
			if rx == "melt" {
				recent.Melted++
			}
			if active() {
				recent.During++
				if afterSecond && hits >= 2 {
					y.FollowUp++
					if rx == "vape" {
						y.FollowVape++
					}
				}
			}
			recent = nil
			label = "hitZ"
		case "Signed Edict":
			if active() && casts > 0 {
				hits++
				if hits == 2 {
					y.DoubleHit++
				}
			}
			label = "hitE"
		case "Done Deal":
			label = "hitQ"
		default:
			if !strings.HasPrefix(a.Info.Abil, "Normal ") {
				return
			}
			label = "hitA"
		}
		if first && c.F < 35*60 {
			r.Events = append(r.Events, []any{c.F, 0, label, math.Round(amount), rx})
		}
	}, key)
}
