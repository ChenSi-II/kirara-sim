package ganyu

import (
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

type iceLotus struct {
	expires  int
	pos      info.Point
	consumed bool
}

var giantIcicle = [15]float64{4.216, 4.5322, 4.8484, 5.27, 5.5862, 5.9024, 6.324, 6.7456, 7.1672, 7.5888, 8.0104, 8.432, 8.959, 9.486, 10.013}

func (c *char) initQixuan() {
	for _, m := range c.Core.Player.Chars() {
		if m.Base.Element == attributes.Cryo {
			c.cryoCount++
		}
		if c.Base.Ascension < 4 {
			continue
		}
		// The extra elemental bonus stacks with the party-wide Cryo bonus.
		fieldBonus := attributes.Stats{attributes.CryoP: .20}
		if m.IsQixuan() {
			for stat := attributes.PyroP; stat <= attributes.DendroP; stat++ {
				fieldBonus[stat] += .20
			}
		}
		m.AddStatMod(character.StatMod{Base: modifier.NewBase("ganyu-field", -1), AffectedStat: attributes.NoStat, Amount: func() []float64 {
			if c.fieldUntil > 0 && c.Core.F < c.fieldUntil && c.Core.Combat.Player().IsWithinArea(c.field) {
				return fieldBonus[:]
			}
			return nil
		}})
	}
	if c.MinorRite {
		c.SetNumCharges(action.ActionSkill, c.Charges(action.ActionSkill)+1)
	}
	buff := attributes.Stats{attributes.CD: .40}
	c.AddStatMod(character.StatMod{Base: modifier.NewBase("ganyu-major", -1), AffectedStat: attributes.CD, Amount: func() []float64 {
		if c.MajorRite() {
			return buff[:]
		}
		return nil
	}})
	if c.Base.Cons < 1 {
		return
	}
	bonus := attributes.Stats{attributes.DmgP: .60}
	c.AddAttackMod(character.AttackMod{Base: modifier.NewBase("ganyu-c1-bloom", -1), Amount: func(a *info.AttackEvent, t info.Target) []float64 {
		if (a.Info.Abil == "Frostflake Arrow Bloom" || a.Info.Abil == "Frostflake Arrow Bloom (Extra)") && c.Core.F < c.fieldUntil && t != nil && t.IsWithinArea(c.field) {
			return bonus[:]
		}
		return nil
	}})
}

func (c *char) takeLotus() bool {
	for _, l := range c.lotuses {
		if !l.consumed && c.Core.F < l.expires && l.pos.Sub(c.Core.Combat.Player().Pos()).MagnitudeSquared() <= 100 {
			l.consumed = true
			return true
		}
	}
	return false
}

func (c *char) extraBloom(a info.AttackInfo, snap info.Snapshot, cb info.AttackCBFunc) info.AttackCBFunc {
	if !c.MinorRite || c.cryoCount < 2 {
		return nil
	}
	done := false
	return func(hit info.AttackCB) {
		if done || c.frostStacks == 0 || hit.Target.Type() != info.TargettableEnemy {
			return
		}
		done = true
		c.frostStacks--
		a.Abil = "Frostflake Arrow Bloom (Extra)"
		a.HitWeakPoint = false
		a.Mult = 3 * ffb[c.TalentLvlAttack()]
		c.Core.QueueAttackWithSnap(a, snap, combat.NewCircleHitOnTarget(hit.Target, nil, 5), 18, cb)
	}
}
