package chongyun

import (
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

func (c *char) initQixuan() {
	bonus := attributes.Stats{attributes.DmgP: 1}
	c.AddAttackMod(character.AttackMod{
		Base: modifier.NewBase("chongyun-major", -1),
		Amount: func(a *info.AttackEvent, _ info.Target) []float64 {
			if c.MajorRite() && (a.Info.AttackTag == attacks.AttackTagElementalArt || a.Info.AttackTag == attacks.AttackTagElementalArtHold) {
				return bonus[:]
			}
			return nil
		},
	})
	if c.Base.Ascension < 4 {
		return
	}
	c.Core.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if a.Info.SourceIsSim || a.Info.ActorIndex != c.Index() || c.Core.Player.Active() != c.Index() ||
			(a.Info.AttackTag != attacks.AttackTagNormal && a.Info.AttackTag != attacks.AttackTagExtra) {
			return
		}
		if c.Core.Status.Duration(skillFieldKey) == 0 || !c.Core.Combat.Player().IsWithinArea(c.skillArea) || c.StatusDuration("chongyun-blade-icd") > 0 {
			return
		}
		c.AddStatus("chongyun-blade-icd", 3*60, false)
		ai := info.AttackInfo{
			ActorIndex: c.Index(), Abil: "Chongyun: Coordinated Spirit Blade",
			AttackTag: attacks.AttackTagElementalArt, StrikeType: attacks.StrikeTypeBlunt,
			Element: attributes.Cryo, Durability: 25, PoiseDMG: 100,
			Mult: .4 * skill[c.TalentLvlSkill()],
		}
		c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(args[0].(info.Target), nil, 3.5), 0, 0, c.makeC4Callback())
	}, "chongyun-blade")
}

func (c *char) c6Rite() {
	if c.MinorRite && c.Base.Cons >= 6 {
		c.AddStatBonus("chongyun-c6-rite", attributes.CD, .60, 12*60)
	}
}
