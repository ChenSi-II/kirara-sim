package vesna

import (
	"github.com/genshinsim/gcsim/internal/frames"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player"
)

// Only the armed jump -> low plunge has a measured timeline.
func (c *char) LowPlungeAttack(p map[string]int) (action.Info, error)  { return c.plunge(p, false) }
func (c *char) HighPlungeAttack(p map[string]int) (action.Info, error) { return c.plunge(p, true) }
func (c *char) plunge(p map[string]int, high bool) (action.Info, error) {
	c.Core.Player.SetAirborne(player.Grounded)
	collisionHit, land, length := 30, 40, 65
	ele := attributes.Physical
	if c.StatusIsActive(spiritbladeArmedKey) {
		ele = attributes.Anemo
		if !high {
			elapsed := 0
			if c.Core.Player.CurrentState() == action.JumpState {
				elapsed = min(plungeCollision-1, c.Core.F-c.Core.Player.CurrentStateStart())
			}
			collisionHit, land, length = plungeCollision-elapsed, plungeLanding-elapsed, plungeEnd-elapsed
		}
	}
	if p["collision"] != 0 {
		ai := info.AttackInfo{ActorIndex: c.Index(), Abil: "Plunge Collision", AttackTag: attacks.AttackTagPlunge, ICDTag: attacks.ICDTagNone, ICDGroup: attacks.ICDGroupDefault, StrikeType: attacks.StrikeTypeDefault, Element: ele, Durability: 25, Mult: collision[c.TalentLvlAttack()]}
		if ele == attributes.Anemo {
			// The armed collision deals Anemo damage. Only landing applies 1U.
			ai.Durability = 0
		}
		c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Core.Combat.PrimaryTarget(), nil, 1), collisionHit, collisionHit)
	}
	mult := lowPlunge[c.TalentLvlAttack()]
	radius := 3.0
	abil := "Low Plunge"
	if high {
		mult = highPlunge[c.TalentLvlAttack()]
		radius = 5
		abil = "High Plunge"
	}
	ai := info.AttackInfo{ActorIndex: c.Index(), Abil: abil, AttackTag: attacks.AttackTagPlunge, ICDTag: attacks.ICDTagNone, ICDGroup: attacks.ICDGroupDefault, StrikeType: attacks.StrikeTypeDefault, Element: ele, Durability: 25, Mult: mult}
	c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Core.Combat.Player(), nil, radius), land, land)
	for range 2 {
		c.queueFeather(land, 0)
	}
	f := frames.InitAbilSlice(length)
	return action.Info{Frames: frames.NewAbilFunc(f), AnimationLength: length, CanQueueAfter: land, State: action.PlungeAttackState}, nil
}
