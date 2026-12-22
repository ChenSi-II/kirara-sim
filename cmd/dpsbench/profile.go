package main

import (
	"math"

	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/keys"
)

// The optional profile is a passive observer. In particular, calling Stats,
// ReactBonus or a modifier's Amount a second time could change the rotation.
// All hit data below comes from the completed damage event.
type profile struct {
	Members [4]profileMember `json:"members"`
	buckets map[hitKey]*hitGroup
}

type profileMember struct {
	Name    string             `json:"name"`
	Element string             `json:"element"`
	Base    map[string]float64 `json:"base"`
	Frames  int                `json:"frames"`
	Applied map[string]int     `json:"applied"`
	Groups  []*hitGroup        `json:"groups"`
	Present map[string]float64 `json:"present"`
}

type hitKey struct {
	Slot    int    `json:"slot"`
	Source  string `json:"source"`
	Kind    string `json:"kind"`
	Element string `json:"element"`
	Scale   string `json:"scale"`
	Seals   int    `json:"seals"`
}

type hitGroup struct {
	hitKey
	Hits         int     `json:"hits"`
	Crits        int     `json:"crits"`
	Damage       float64 `json:"damage"`
	Off          float64 `json:"off"`
	Amplified    float64 `json:"amplified"`
	Vapes        int     `json:"vapes"`
	CritWeight   float64 `json:"critWeight"`
	RawRate      float64 `json:"rawRate"`
	Excess       float64 `json:"excess"`
	Capped       int     `json:"capped"`
	CritDamage   float64 `json:"cd"`
	Atk          float64 `json:"atk"`
	HP           float64 `json:"hp"`
	EM           float64 `json:"em"`
	ElementBonus float64 `json:"elementBonus"`
	Bonus        float64 `json:"bonus"`
	// Sensitivity to one unit of additive DMG bonus at fixed hits, for
	// ordinary damage only. This is also the coefficient for a bonus
	// restricted to any subset of damage types such as Charged Attack.
	BonusSlope float64 `json:"bonusSlope"`
}

func newProfile() *profile {
	return &profile{buckets: make(map[hitKey]*hitGroup)}
}

func kind(tag attacks.AttackTag) string {
	switch tag {
	case attacks.AttackTagNormal:
		return "normal"
	case attacks.AttackTagExtra:
		return "charged"
	case attacks.AttackTagPlunge:
		return "plunge"
	case attacks.AttackTagElementalArt, attacks.AttackTagElementalArtHold:
		return "skill"
	case attacks.AttackTagElementalBurst:
		return "burst"
	case attacks.AttackTagWeaponSkill:
		return "weapon"
	case attacks.AttackTagRelicSkill:
		return "artifact"
	}
	if tag.IsReaction() {
		return "reaction"
	}
	return "other"
}

// This describes the multiplier term only. Flat additions may scale from a
// different character and are deliberately not credited to this stat.
func multiplierStat(a info.AttackInfo) string {
	switch {
	case a.Mult == 0:
		return "flat"
	case a.UseHP:
		return "hp"
	case a.UseDef:
		return "def"
	case a.UseEM:
		return "em"
	default:
		return "atk"
	}
}

func (h *hitGroup) record(a *info.AttackEvent, d float64, crit, off bool) {
	h.Hits++
	h.Damage += d
	if off {
		h.Off += d
	}
	if crit {
		h.Crits++
	}
	if a.Info.Amped {
		h.Amplified += d
		if a.Info.AmpType == info.ReactionTypeVaporize {
			h.Vapes++
		}
	}
	s := a.Snapshot.Stats
	if !a.Info.HitWeakPoint && (!a.Info.AttackTag.IsReaction() || a.Info.AttackTag.IsDirect()) {
		h.CritWeight += d
		h.RawRate += d * a.CritBeforeClamp
		h.Excess += d * math.Max(0, a.CritBeforeClamp-1)
		if a.CritBeforeClamp >= 1 {
			h.Capped++
		}
		h.CritDamage += d * s[attributes.CD]
	}
	h.Atk += d * s.TotalATK()
	h.HP += d * s.MaxHP()
	h.EM += d * s[attributes.EM]
	if !a.Info.AttackTag.IsReaction() {
		element := attributes.EleToDmgP(a.Info.Element)
		var elemental float64
		if element != attributes.NoStat {
			elemental = s[element]
		}
		bonus := elemental + s[attributes.DmgP]
		h.ElementBonus += d * elemental
		h.Bonus += d * bonus
		if bonus > -1 {
			h.BonusSlope += d / (1 + bonus)
		}
	}
}

// Presence is co-occurrence at impact, never a causal damage attribution.
// The names identify the monitored effects in the example party only and
// have no bearing on damage classification, roles, or stat sensitivities.
var observedStatuses = [...]string{
	"grace-of-kenosis", "guidance-of-theosis", "nicole-c2",
	"pingmo-c6", "yelan-a4", "qixuan-major",
}

func (p *profile) observe(c *core.Core, first bool) func() {
	const key = "bench-profile"
	chars := c.Player.Chars()
	seals := [4]int{-1, -1, -1, -1}
	if first {
		for i, ch := range chars {
			m := &p.Members[i]
			m.Name, m.Element = ch.Base.Key.String(), ch.Base.Element.String()
			m.Base = make(map[string]float64)
			for j, v := range ch.BaseStats {
				if v != 0 {
					m.Base[attributes.Stat(j).String()] = v
				}
			}
			m.Applied = make(map[string]int)
			m.Present = make(map[string]float64)
		}
	}
	active, from := c.Player.Active(), 0
	c.Events.Subscribe(event.OnCharacterSwap, func(args ...any) {
		p.Members[active].Frames += c.F - from
		active, from = args[1].(int), c.F
	}, key)
	c.Events.Subscribe(event.OnActionExec, func(args ...any) {
		i := args[0].(int)
		if args[1].(action.Action) == action.ActionCharge && chars[i].Base.Key == keys.Yanfei {
			n, err := chars[i].Condition([]string{"seal-count"})
			if err != nil {
				panic(err)
			}
			seals[i] = n.(int)
		}
	}, key)
	c.Events.Subscribe(event.OnElementApplied, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		i := a.Info.ActorIndex
		if !a.Info.SourceIsSim && i >= 0 && i < len(chars) {
			p.Members[i].Applied[a.Info.Element.String()]++
		}
	}, key)
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		i := a.Info.ActorIndex
		d := args[2].(float64)
		if a.Info.SourceIsSim || i < 0 || i >= len(chars) || d <= 0 {
			return
		}
		k := hitKey{i, a.Info.Abil, kind(a.Info.AttackTag), a.Info.Element.String(), multiplierStat(a.Info), -1}
		if a.Info.Abil == "Charge Attack" && chars[i].Base.Key == keys.Yanfei {
			k.Seals = seals[i]
		}
		m := &p.Members[i]
		h := p.buckets[k]
		if h == nil {
			h = &hitGroup{hitKey: k}
			m.Groups = append(m.Groups, h)
			p.buckets[k] = h
		}
		h.record(a, d, args[3].(bool), c.Player.Active() != i)
		for _, name := range observedStatuses {
			if chars[i].StatusIsActive(name) {
				m.Present[name] += d
			}
		}
	}, key)
	return func() { p.Members[active].Frames += c.F - from }
}
