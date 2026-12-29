package chongyun

import (
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/info"
)

// Estimate the spin timing from Noelle until Chongyun's frames are measured.
const (
	spinWindup = 56
	spinFrames = 23
)

func spins(p map[string]int) int {
	return max(1, min(p["spins"], 5*60/spinFrames))
}

func (c *char) ActionStam(a action.Action, p map[string]int) float64 {
	if a == action.ActionCharge {
		return 40 * float64(spins(p)*spinFrames) / 60
	}
	return c.Character.ActionStam(a, p)
}

func (c *char) ChargeAttack(p map[string]int) (action.Info, error) {
	lastSpin := spinWindup + spins(p)*spinFrames
	finalStart := lastSpin + 13
	act := action.Info{
		Frames: func(next action.Action) int {
			switch next {
			case action.ActionDash, action.ActionJump, action.ActionSwap:
				return lastSpin
			case action.ActionSkill, action.ActionBurst:
				return finalStart + 63
			default:
				return finalStart + 108
			}
		},
		AnimationLength: finalStart + 108,
		CanQueueAfter:   lastSpin,
		State:           action.ChargeAttackState,
	}
	for i := 1; i <= spins(p); i++ {
		act.QueueAction(func() { c.chargeHit(false) }, spinWindup+i*spinFrames)
	}
	act.QueueAction(func() { c.chargeHit(true) }, finalStart+26)
	return act, nil
}

func (c *char) chargeHit(final bool) {
	ai := info.AttackInfo{
		ActorIndex: c.Index(), Abil: "Charge Attack", AttackTag: attacks.AttackTagExtra,
		Element: attributes.Physical, Durability: 25, StrikeType: attacks.StrikeTypeBlunt,
		ICDTag: attacks.ICDTagNormalAttack, ICDGroup: attacks.ICDGroupDefault,
		Mult: charge[c.TalentLvlAttack()][0], PoiseDMG: 60,
		HitlagFactor: .01, HitlagHaltFrames: .03 * 60, CanBeDefenseHalted: true, IsDeployable: true,
	}
	offset, radius := .3, 3.
	if final {
		ai.Abil = "Charge Attack (Finisher)"
		ai.Mult = charge[c.TalentLvlAttack()][1]
		ai.PoiseDMG, ai.HitlagHaltFrames = 120, .15*60
		offset, radius = 0, 3.5
	}
	ap := combat.NewCircleHitOnTarget(c.Core.Combat.Player(), info.Point{Y: offset}, radius)
	c.Core.QueueAttack(ai, ap, 0, 0, c.makeC4Callback())
}
