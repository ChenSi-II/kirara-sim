package pingmo

import (
	tmpl "github.com/genshinsim/gcsim/internal/template/character"
	"github.com/genshinsim/gcsim/internal/template/character/preview"
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

type char struct {
	*preview.Chain
	until, seeds, reduction int
	upgraded                bool
	ready                   [2]int
	scenes                  [3]int
	c6Hits                  int
}

func NewChar(s *core.Core, w *character.CharWrapper, _ info.CharacterProfile) error {
	c := &char{Chain: &preview.Chain{Character: tmpl.NewWithWrapper(s, w), Table: &normal, Element: attributes.Physical, Timing: &attackTiming}}
	c.NormalHitNum = len(attackTiming.Normals)
	c.SkillCon, c.BurstCon = 3, 5
	c.EnergyMax = 55
	w.Character = c
	return nil
}

const (
	dust     = "pingmo-dust"
	infusion = "pingmo-c6-infusion"
)
const (
	lotus = iota
	pavilion
	zither
)

var scenes = [3]string{"Pingmo: Lotus", "Pingmo: Pavilion", "Pingmo: Zither"}

func (c *char) Init() error {
	for _, m := range c.Core.Player.Chars() {
		if m.Index() != c.Index() && m.IsLiyue() && c.Base.Ascension >= 1 {
			c.reduction = min(48, c.reduction+24)
		}
		if c.IsQixuan() && (m.IsQixuan() || c.Base.Cons >= 2) {
			bonus := attributes.Stats{attributes.ATKP: .30}
			m.AddStatMod(character.StatMod{Base: modifier.NewBase("pingmo-major", -1), AffectedStat: attributes.ATKP, Amount: func() []float64 {
				if c.MajorRite() {
					return bonus[:]
				}
				return nil
			}})
		}
	}
	c.Core.Events.Subscribe(event.OnEnemyHit, c.spendDust, "pingmo-dust")
	c.Core.Events.Subscribe(event.OnEnemyDamage, c.trigger, "pingmo-field")
	return nil
}

func (c *char) gainDust(n int) {
	for _, m := range c.Core.Player.Chars() {
		if m != c.CharWrapper && (!c.MinorRite || !m.IsQixuan() && c.Base.Cons < 2) {
			continue
		}
		if m.StatusDuration(dust) == 0 {
			m.SetTag(dust, 0)
		}
		m.SetTag(dust, min(5, m.Tag(dust)+n))
		m.AddStatus(dust, 1200, false)
		if c.Base.Cons >= 6 {
			m.AddStatBonus("pingmo-c6", attributes.CD, 1, 180)
		}
	}
}

// Separate per-character counters are consumed once per enemy, before damage.
func (c *char) spendDust(args ...any) {
	a := args[1].(*info.AttackEvent)
	i := a.Info.ActorIndex
	if a.Info.SourceIsSim || i < 0 || i >= len(c.Core.Player.Chars()) {
		return
	}
	tag := a.Info.AttackTag
	if i == c.Index() && tag == attacks.AttackTagNormal && c.c6Hits > 0 && c.StatusDuration(infusion) > 0 {
		a.Info.FlatDmg += 5 * c.TotalAtk()
		c.c6Hits--
		if c.c6Hits == 0 {
			c.DeleteStatus(infusion)
		}
	}
	m := c.Core.Player.ByIndex(i)
	if m.StatusDuration(dust) == 0 || m.Tag(dust) == 0 {
		return
	}
	active := i == c.Core.Player.Active()
	if active && !tag.IsNormalChargedPlunge() || !active && !tag.IsSkillOrBurst() {
		return
	}
	v := skill[c.TalentLvlSkill()]
	capATK, mult := v[4], v[2]
	if !active {
		mult = v[3]
	}
	if c.Base.Cons >= 1 {
		capATK = 3000
	}
	if c.Base.Cons >= 2 {
		mult *= 1.6
	}
	a.Info.FlatDmg += mult * min(capATK, c.TotalAtk())
	m.SetTag(dust, m.Tag(dust)-1)
}

func (c *char) Snapshot(a *info.AttackInfo) info.Snapshot {
	if a.AttackTag.IsNormalChargedPlunge() && c.StatusDuration(infusion) > 0 {
		a.Element = attributes.Hydro
		a.IgnoreInfusion = true
	}
	return c.Character.Snapshot(a)
}

func (c *char) trigger(args ...any) {
	if c.Core.F >= c.until || c.seeds == 0 {
		return
	}
	a := args[1].(*info.AttackEvent)
	if a.Info.SourceIsSim || a.Info.ActorIndex < 0 {
		return
	}
	if a.Info.ActorIndex == c.Index() {
		for _, name := range scenes {
			if a.Info.Abil == name {
				return
			}
		}
	}
	var kind, icd int
	switch {
	case a.Info.AttackTag.IsNormalChargedPlunge() && a.Info.ActorIndex == c.Core.Player.Active():
		kind, icd = lotus, 180
	case a.Info.AttackTag.IsSkillOrBurst():
		kind, icd = pavilion, 240
	default:
		return
	}
	target := args[0].(info.Target)
	if c.Core.F < c.ready[kind] || !target.IsWithinArea(c.area()) {
		return
	}
	c.seeds--
	c.ready[kind] = c.Core.F + icd - c.reduction
	c.manifest(kind, target)
}

func (c *char) area() info.AttackPattern {
	return combat.NewCircleHitOnTarget(c.Core.Combat.Player(), nil, 10)
}

func (c *char) manifest(kind int, target info.Target) {
	c.scenes[kind] = c.Core.F + 360
	if c.Base.Cons >= 1 {
		c.AddStatBonus(scenes[kind], attributes.ATKP, .10, 360)
	}
	if min(c.scenes[0], c.scenes[1], c.scenes[2]) > c.Core.F {
		c.a4()
	}
	if c.Base.Cons >= 4 {
		for _, e := range c.Core.Combat.EnemiesWithinArea(c.area(), nil) {
			e.AddDefMod(info.DefMod{Base: modifier.NewBase("pingmo-c4", 360), Value: -.30})
		}
	}
	c.gainDust(1)
	a := info.AttackInfo{ActorIndex: c.Index(), Abil: scenes[kind], Element: attributes.Hydro, Durability: 25, IsDeployable: true}
	if c.upgraded {
		a.Mult = burst[c.TalentLvlBurst()][1+kind]
		a.AttackTag = attacks.AttackTagElementalBurst
		a.ICDTag = attacks.ICDTagElementalBurst
	} else {
		a.AttackTag = attacks.AttackTagNone
		a.DoNotLog = true
	}
	c.Core.QueueAttack(a, combat.NewCircleHitOnTarget(target, nil, 4), 0, 0)
}

func (c *char) a4() {
	if c.Base.Ascension < 4 {
		return
	}
	if c.Base.Cons >= 1 {
		c.AddStatBonus("pingmo-c1", attributes.ATKP, .2, 600)
	}
	value := min(.40, c.TotalAtk()*.00016)
	for _, m := range c.Core.Player.Chars() {
		m.AddElementalBonus("pingmo-a4", value, 600)
	}
}

func (c *char) field(upgrade bool) {
	v := skill[c.TalentLvlSkill()]
	if !upgrade || c.Core.F >= c.until {
		c.seeds = 0
		c.ready = [2]int{}
	}
	c.upgraded = upgrade
	duration := int(60 * v[1])
	end := c.Core.F + duration
	c.until = end
	for delay := int(60*v[5]) - c.reduction; delay < duration; delay += int(60*v[5]) - c.reduction {
		c.Core.Tasks.Add(func() {
			if c.until == end {
				c.seeds++
			}
		}, delay)
	}
	if !upgrade {
		return
	}
	interval := int(60*burst[c.TalentLvlBurst()][4]) - c.reduction
	for delay := interval; delay < duration; delay += interval {
		c.Core.Tasks.Add(func() {
			if c.until != end {
				return
			}
			targets := c.Core.Combat.EnemiesWithinArea(c.area(), nil)
			if len(targets) > 0 {
				c.manifest(zither, targets[0])
			}
		}, delay)
	}
}

func (c *char) Skill(p map[string]int) (action.Info, error) {
	v := skill[c.TalentLvlSkill()]
	c.field(false)
	c.Core.QueueAttack(info.AttackInfo{ActorIndex: c.Index(), Abil: "Pingmo: Field", AttackTag: attacks.AttackTagElementalArt,
		Element: attributes.Hydro, Mult: v[0], Durability: 25, ICDTag: attacks.ICDTagElementalArt}, c.area(), skillTiming.Hit, skillTiming.Hit, c.SkillParticleCB(p))
	c.SetCD(action.ActionSkill, int(v[6]*60))
	return skillTiming.Animation(action.SkillState), nil
}

func (c *char) Burst(map[string]int) (action.Info, error) {
	v := burst[c.TalentLvlBurst()]
	c.ConsumeEnergy(0)
	c.SetCD(action.ActionBurst, int(v[5]*60))
	c.field(true)
	c.gainDust(3)
	for i := range c.scenes {
		c.scenes[i] = c.Core.F + 360
	}
	c.a4()
	if c.Base.Cons >= 6 {
		c.c6Hits = 7
		c.AddStatus(infusion, 480, false)
	}
	c.Core.QueueAttack(info.AttackInfo{ActorIndex: c.Index(), Abil: "Pingmo: Three Refrains", AttackTag: attacks.AttackTagElementalBurst,
		Element: attributes.Hydro, Mult: v[0], Durability: 25}, c.area(), burstTiming.Hit, burstTiming.Hit)
	return burstTiming.Animation(action.BurstState), nil
}
