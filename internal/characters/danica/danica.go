package danica

import (
	"github.com/genshinsim/gcsim/internal/template/character"
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	wrapper "github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/core/player/shield"
	"github.com/genshinsim/gcsim/pkg/reactable"
)

type form int

const (
	unassigned form = iota
	guard
	cleaner
)

type char struct {
	*character.Character
	mode                                                                   form
	guardBuff                                                              float64
	anchorUntil, guardReady, resolve, sweeps                               int
	burstUntil, coordReady, resolveReady, energyReady, orderUntil, c4Ready int
	openingGuard, burstResolveGranted                                      bool
	songs                                                                  [info.MaxChars]int
}

func NewChar(s *core.Core, w *wrapper.CharWrapper, _ info.CharacterProfile) error {
	c := &char{Character: character.NewWithWrapper(s, w), openingGuard: w.Base.Cons >= 2}
	c.EnergyMax = 60
	c.NormalHitNum = 4
	c.BurstCon = 3
	c.SkillCon = 5
	w.Character = c
	return nil
}
func (c *char) anchored() bool { return c.anchorUntil > c.Core.F }
func (c *char) radiance() bool {
	return c.StatusIsActive(reactable.PolestarFieldKey) || c.Core.StarReactions.SuperconductActive
}
func (c *char) Init() error {
	c.Core.Flags.Custom[reactable.StellarConductEnableKey] = 1
	c.Core.StarReactions.SuperconductEnabled = true
	c.initBuffs()
	c.Core.Events.Subscribe(event.OnTick, func(...any) {
		c.grantBurstResolve()
	}, "danica-burst-resolve")
	c.Core.Events.Subscribe(event.OnCharacterSwap, func(args ...any) {
		from, to := args[0].(int), args[1].(int)
		if from == c.Index() {
			c.orderUntil = 0
			if c.mode == cleaner {
				c.endShield()
			}
		}
		if to == c.Index() && c.canGuard() {
			c.Core.Events.Emit(event.OnSkill)
			c.LockSwapSkill(c.specialGuard(nil))
		}
	}, "danica-swap")
	c.Core.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if !c.anchored() || a.Info.ActorIndex == c.Index() || a.Info.ActorIndex != c.Core.Player.Active() || (a.Info.Element != attributes.Electro && a.Info.Element != attributes.Cryo) {
			return
		}
		if c.mode != cleaner && c.Core.F >= c.resolveReady {
			c.resolve = min(100, c.resolve+50)
			c.resolveReady = c.Core.F + 6
		}
		if c.Core.F >= c.coordReady {
			c.coordReady = c.Core.F + 90
			c.anchorHit("Anchor coordinated attack", skill[c.TalentLvlSkill()][3], coordHit)
		}
	}, "danica-anchor")
	return nil
}
func (c *char) resetAnchor() {
	c.anchorUntil = c.Core.F + int(skill[c.TalentLvlSkill()][10]*60)
	if c.Base.Cons >= 2 {
		for i := range c.songs {
			c.songs[i] = 10
		}
	}
	expiry := c.anchorUntil
	c.Core.Tasks.Add(func() {
		if c.anchorUntil == expiry {
			c.endAnchor()
		}
	}, expiry-c.Core.F)
	c.applyShred()
}
func (c *char) endAnchor() {
	c.endShield()
	c.anchorUntil = 0
	c.mode = unassigned
	c.resolve = 0
	c.sweeps = 0
	c.burstResolveGranted = false
	c.orderUntil = 0
	c.NormalCounter = 0
}
func (c *char) endShield() {
	if s, ok := c.Core.Player.Shields.Get(shield.DanicaGuard).(*shield.Tmpl); ok && s.Expires > c.Core.F {
		s.Expires = c.Core.F + 1
	}
}
func (c *char) giveShield() {
	p := skill[c.TalentLvlSkill()]
	c.Core.Player.Shields.Add(&shield.Tmpl{ActorIndex: c.Index(), Target: -1, Name: "Guard Shield", Src: c.Core.F, ShieldType: shield.DanicaGuard, Ele: attributes.Electro, HP: p[4]*c.TotalAtk() + p[5], Expires: c.anchorUntil})
}
func (c *char) canGuard() bool {
	return c.openingGuard || (c.anchored() && c.mode != cleaner && c.resolve >= 100 && c.Core.F >= c.guardReady)
}
func (c *char) canSweep() bool { return c.anchored() && c.mode != guard && c.resolve >= 100 }

// The refill happens once when the burst window, Cleaner form, and Radiance overlap.
func (c *char) grantBurstResolve() {
	if c.mode == cleaner && !c.burstResolveGranted && c.Core.F < c.burstUntil && c.radiance() {
		c.resolve = 100
		c.burstResolveGranted = true
	}
}

func (c *char) specialEnergy() {
	if c.Base.Cons >= 1 && c.Core.F >= c.energyReady {
		c.AddEnergy("danica-c1", 20)
		c.energyReady = c.Core.F + 840
	}
}
func (c *char) specialGuard(params map[string]int) action.Info {
	c.mode = guard
	c.resolve = 0
	c.sweeps = 0
	c.resetAnchor()
	c.giveShield()
	c.specialEnergy()
	c.guardReady = c.Core.F + int(skill[c.TalentLvlSkill()][11]*60) + skillCDDelay
	if c.openingGuard {
		c.orderUntil = c.Core.F + 360
		c.openingGuard = false
	}
	c.stellarHit("Guardian's Resolve", skill[c.TalentLvlSkill()][1], guardHit, c.SkillParticleCBWithICD(params, 5, 16*60))
	a := animation(guardLength, action.SkillState)
	a.CanQueueAfter = guardToBurst
	a.Frames = func(next action.Action) int {
		if next == action.ActionBurst {
			return guardToBurst
		}
		return guardLength
	}
	return a
}
func (c *char) specialSweep(factor float64) {
	if c.mode == guard {
		c.endShield()
	}
	c.mode = cleaner
	c.resolve = 0
	c.sweeps++
	c.grantBurstResolve()
	p := skill[c.TalentLvlSkill()]
	mult := p[2]
	if c.Core.F < c.burstUntil && c.radiance() {
		bonus := burst[c.TalentLvlBurst()][7]
		if c.Base.Cons >= 1 {
			bonus *= 2.2
		}
		mult += bonus
	}
	if c.sweeps == 1 && c.Base.Cons >= 4 {
		c.giveShield()
	}
	c.specialEnergy()
	c.stellarHit("Sweeper's Resolve", factor*mult, 0)
	if c.sweeps >= 5 {
		c.endAnchor()
	}
}
func (c *char) ActionReady(a action.Action, p map[string]int) (bool, action.Failure) {
	if a == action.ActionSkill && (c.canSweep() || c.openingGuard) {
		return true, action.NoFailure
	}
	return c.Character.ActionReady(a, p)
}
