package kachina

import (
	"github.com/genshinsim/gcsim/internal/frames"
	"github.com/genshinsim/gcsim/internal/template/crystallize"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/construct"
	"github.com/genshinsim/gcsim/pkg/core/info"
)

const twirlyKey = "kachina-turbo-twirly"

func (c *char) Skill(p map[string]int) (action.Info, error) {
	if c.ns.HasBlessing() {
		c.mounted = !c.mounted
		c.pickupShards()
	} else {
		c.summonTwirly(p["mount"] != 0 || p["hold"] != 0, skillParam[2][c.TalentLvlSkill()])
		c.SetCD(action.ActionSkill, int(skillParam[3][c.TalentLvlSkill()]*60))
	}
	f := frames.InitAbilSlice(42)
	return action.Info{Frames: frames.NewAbilFunc(f), AnimationLength: 42, CanQueueAfter: 28, State: action.SkillState}, nil
}
func (c *char) pickupShards() {
	if c.Base.Cons < 1 {
		return
	}
	for _, g := range c.Core.Combat.Gadgets() {
		if s, ok := g.(*crystallize.Shard); ok && s.Pos().Distance(c.Core.Combat.Player().Pos()) <= 8 {
			s.AddShieldKillShard()
		}
	}
}
func (c *char) summonTwirly(mounted bool, points float64) {
	c.twirlySrc++
	src := c.twirlySrc
	c.ns.EnterBlessing(points)
	c.AddStatus(twirlyKey, -1, false)
	c.mounted = mounted
	c.twirlyPos = c.Core.Combat.Player().Pos()
	c.Core.Constructs.New(&twirly{char: c, src: src}, true)
	if mounted {
		c.pickupShards()
	}
	var pulse func()
	pulse = func() {
		if !c.ns.HasBlessing() || c.twirlySrc != src {
			return
		}
		if !c.mounted {
			c.slam(1)
		}
		if c.ns.HasBlessing() {
			c.QueueCharTask(pulse, 120)
		}
	}
	c.QueueCharTask(pulse, 30)
}
func (c *char) slam(index int) {
	if !c.ns.HasBlessing() {
		return
	}
	lvl := c.TalentLvlSkill()
	ai := info.AttackInfo{ActorIndex: c.Index(), Abil: "Turbo Twirly", AttackTag: attacks.AttackTagElementalArt, AdditionalTags: []attacks.AttackTag{attacks.AttackTagNightsoul}, ICDTag: attacks.ICDTagElementalArt, ICDGroup: attacks.ICDGroupDefault, StrikeType: attacks.StrikeTypeBlunt, Element: attributes.Geo, Durability: 25, UseDef: true, Mult: skill[index][lvl]}
	if c.Base.Ascension >= 4 {
		ai.FlatDmg = .2 * c.TotalDef(false)
	}
	if c.mounted {
		c.twirlyPos = c.Core.Combat.Player().Pos()
	}
	// Sheet 数据表 lists a 4 m slam and a 5.2 m enhanced slam.
	radius := 4.
	if c.StatusIsActive(drillFieldKey) {
		radius = 5.2
	}
	c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.twirlyPos, nil, radius), 0, 0, c.twirlyParticle)
	c.ns.ConsumePoints(c.slamCost)
	if c.ns.Points() <= 0 {
		c.Core.Constructs.Destroy(-c.twirlySrc)
	}
}
func (c *char) twirlyParticle(a info.AttackCB) {
	if a.Target.Type() == info.TargettableEnemy && !c.StatusIsActive("kachina-particle-icd") {
		// One roll per 0.2s, including when one slam hits multiple enemies.
		c.AddStatus("kachina-particle-icd", 12, true)
		if c.Core.Rand.Float64() < 2.0/3.0 {
			c.Core.QueueParticle(c.Base.Key.String(), 1, attributes.Geo, c.ParticleDelay)
		}
	}
}

type twirly struct {
	char *char
	src  int
}

func (t *twirly) OnDestruct() {
	c := t.char
	if c.twirlySrc == t.src {
		c.ns.ExitBlessing()
		c.ns.ClearPoints()
		c.DeleteStatus(twirlyKey)
		c.mounted = false
	}
}
func (t *twirly) Key() int                         { return -t.src }
func (t *twirly) Type() construct.GeoConstructType { return construct.GeoConstructKachinaSkill }
func (t *twirly) Expiry() int                      { return -1 }
func (t *twirly) IsLimited() bool                  { return true }
func (t *twirly) Count() int                       { return 1 }
func (t *twirly) Pos() info.Point {
	if t.char.mounted {
		return t.char.Core.Combat.Player().Pos()
	}
	return t.char.twirlyPos
}
func (t *twirly) Direction() info.Point { return info.Point{} }
func (c *char) ActionReady(a action.Action, p map[string]int) (bool, action.Failure) {
	if a == action.ActionSkill && c.ns.HasBlessing() {
		return true, action.NoFailure
	}
	return c.Character.ActionReady(a, p)
}
func (c *char) Condition(fields []string) (any, error) {
	if len(fields) > 1 && fields[0] == "nightsoul" {
		return c.ns.Condition(fields)
	}
	return c.Character.Condition(fields)
}
