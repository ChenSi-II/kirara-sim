package iansan

import (
	"github.com/genshinsim/gcsim/internal/frames"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player"
)

func (c *char) LowPlungeAttack(p map[string]int) (action.Info, error)  { return c.plunge(p, false) }
func (c *char) HighPlungeAttack(p map[string]int) (action.Info, error) { return c.plunge(p, true) }

// TODO: replace conservative hitmarks/cancels when verified frame data is available.
func (c *char) plunge(p map[string]int, high bool) (action.Info, error) {
	c.Core.Player.SetAirborne(player.Grounded)
	if p["collision"] != 0 {
		ai := info.AttackInfo{ActorIndex: c.Index(), Abil: "Plunge Collision", AttackTag: attacks.AttackTagPlunge, ICDTag: attacks.ICDTagNone, ICDGroup: attacks.ICDGroupDefault, StrikeType: attacks.StrikeTypePierce, Element: attributes.Physical, Mult: collision[c.TalentLvlAttack()]}
		c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Core.Combat.PrimaryTarget(), nil, 1), 30, 30)
	}
	mult, radius, abil := lowPlunge[c.TalentLvlAttack()], 3.0, "Low Plunge"
	if high {
		mult, radius, abil = highPlunge[c.TalentLvlAttack()], 5.0, "High Plunge"
	}
	ai := info.AttackInfo{ActorIndex: c.Index(), Abil: abil, AttackTag: attacks.AttackTagPlunge, ICDTag: attacks.ICDTagNone, ICDGroup: attacks.ICDGroupDefault, StrikeType: attacks.StrikeTypePierce, Element: attributes.Physical, Mult: mult}
	c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Core.Combat.Player(), nil, radius), 40, 40)
	f := frames.InitAbilSlice(65)
	return action.Info{Frames: frames.NewAbilFunc(f), AnimationLength: 65, CanQueueAfter: 40, State: action.PlungeAttackState}, nil
}

var collision = []float64{0.639324, 0.691362, 0.7434, 0.81774, 0.869778, 0.92925, 1.011024, 1.092798, 1.174572, 1.26378, 1.352988, 1.442196, 1.531404, 1.620612, 1.70982}
var lowPlunge = []float64{1.278377, 1.382431, 1.486485, 1.635134, 1.739187, 1.858106, 2.02162, 2.185133, 2.348646, 2.527025, 2.705403, 2.883781, 3.062159, 3.240537, 3.418915}
var highPlunge = []float64{1.596762, 1.726731, 1.8567, 2.04237, 2.172339, 2.320875, 2.525112, 2.729349, 2.933586, 3.15639, 3.379194, 3.601998, 3.824802, 4.047606, 4.27041}
