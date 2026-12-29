package recorded

import (
	"github.com/genshinsim/gcsim/internal/frames"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/info"
)

func (c *char) Skill(map[string]int) (action.Info, error) {
	c.skillStart = c.Core.F
	lvl := c.TalentLvlSkill()
	first := info.AttackInfo{ActorIndex: c.Index(), Abil: "Prism Shot 1", AttackTag: attacks.AttackTagElementalArt, ICDTag: attacks.ICDTagNone, ICDGroup: attacks.ICDGroupDefault, StrikeType: attacks.StrikeTypeDefault, Element: attributes.Cryo, Durability: 25, Mult: skill[0][lvl]}
	// Images 1/6: E shots at .600/.800s. They remain scheduled after
	// the .616s animation finishes; see PLACEHOLDER_FRAMES.md.
	c.Core.QueueAttack(first, combat.NewCircleHitOnTarget(c.Core.Combat.PrimaryTarget(), nil, 2), 36, 36, c.particleCB)
	second := first
	second.Abil = "Prism Shot 2"
	// The second prism shot is chosen before the first can trigger a field.
	// Only the first shot applies Cryo (BV1txKd6sEig, 00:20 and 00:35).
	second.Durability = 0
	if c.SuperconductRadiance() {
		second.AttackTag, second.ICDTag, second.Mult = attacks.AttackTagReactionStarSuperconduct, attacks.ICDTagNone, skill[1][lvl]
	} else if c.DiffusionRadiance() {
		second.AttackTag, second.ICDTag, second.Mult = attacks.AttackTagDirectStellarSwirl, attacks.ICDTagNone, skill[2][lvl]
	}
	if c.Base.Ascension >= 1 && c.resolutionPower > 50 && (c.SuperconductRadiance() || c.DiffusionRadiance()) {
		second.Mult *= 4
	}
	// E repairs Faggio regardless of Ascension or Stellar status. The repair
	// removes the entire current decoding-power bar. The reduction still feeds
	// A1's power-removed tactic counter and exits Overdrive below 50 power.
	c.reduceResolutionPower(c.resolutionPower)
	c.Core.QueueAttack(second, combat.NewCircleHitOnTarget(c.Core.Combat.PrimaryTarget(), nil, 2), 48, 48)
	c.SetCD(action.ActionSkill, int(skillParam[2][lvl]*60))
	f := frames.InitAbilSlice(37)
	return action.Info{Frames: frames.NewAbilFunc(f), AnimationLength: 37, CanQueueAfter: 37, State: action.SkillState}, nil
}

func (c *char) particleCB(a info.AttackCB) {
	if a.Target.Type() == info.TargettableEnemy && c.StatusDuration("sandrone-particle-icd") == 0 {
		c.AddStatus("sandrone-particle-icd", 150, false)
		c.Core.QueueParticle(c.Base.Key.String(), 1, attributes.Cryo, c.ParticleDelay)
	}
}
