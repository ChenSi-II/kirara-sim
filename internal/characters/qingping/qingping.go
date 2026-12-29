package qingping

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
	board       info.AttackPattern
	until       int
	ready       [2]int
	white       int
	captured    map[info.TargetKey]bool
	stacks      [3]int
	enhanced    bool
	c2          int
	energyReady int
}

func NewChar(s *core.Core, w *character.CharWrapper, _ info.CharacterProfile) error {
	c := &char{Chain: &preview.Chain{Character: tmpl.NewWithWrapper(s, w), Table: &normal, Element: attributes.Cryo, Timing: &attackTiming}}
	c.EnergyMax = 60
	c.NormalHitNum = len(attackTiming.Normals)
	c.SkillCon, c.BurstCon = 3, 5
	w.Character = c
	return nil
}

const capture = "Qingping: Capture"

func (c *char) Init() error {
	c.Core.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if c.Core.F >= c.until || a.Info.SourceIsSim || a.Info.ActorIndex < 0 || a.Info.AttackTag == attacks.AttackTagNone || a.Info.AttackTag.IsReaction() && !a.Info.AttackTag.IsDirect() {
			return
		}
		if !args[0].(info.Target).IsWithinArea(c.board) {
			return
		}
		source := 0
		if a.Info.ActorIndex != c.Core.Player.Active() {
			source = 1
		}
		if c.Core.F < c.ready[source] {
			return
		}
		c.ready[source] = c.Core.F + int(60*skill[c.TalentLvlSkill()][3+source])
		c.place()
	}, "qingping-stones")
	c.Core.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if a.Info.ActorIndex != c.Index() || a.Info.Abil != capture {
			return
		}
		id := args[0].(info.Target).Key()
		if !c.captured[id] {
			c.captured[id] = true
			a.Info.Mult += skill[c.TalentLvlSkill()][2]
		}
	}, "qingping-black")
	for _, m := range c.Core.Player.Chars() {
		if m != c.CharWrapper && (!m.IsQixuan() || !c.IsQixuan()) {
			continue
		}
		var b attributes.Stats
		m.AddStatMod(character.StatMod{Base: modifier.NewBase("qingping-board", -1), AffectedStat: attributes.NoStat, Amount: func() []float64 {
			if c.Core.F >= c.until {
				return nil
			}
			unit := .05
			if c.Base.Cons >= 6 {
				unit *= 1.5
			}
			b[attributes.DmgP] = 0
			if m != c.CharWrapper {
				if !c.MajorRite() {
					return nil
				}
				unit *= .60
			} else {
				b[attributes.DmgP] = float64(c.c2) * .25
			}
			b[attributes.DmgP] += float64(c.stacks[0]) * unit
			b[attributes.CR] = float64(c.stacks[1]) * unit
			b[attributes.ER] = float64(c.stacks[2]) * unit
			return b[:]
		}})
	}
	return nil
}

func (c *char) place() {
	if c.Core.F >= c.until {
		return
	}
	if c.Base.Ascension >= 1 {
		limit := 4
		if c.MinorRite {
			limit = 6
		}
		var options [3]int
		n := 0
		for i, count := range c.stacks {
			if count < limit {
				options[n] = i
				n++
			}
		}
		if n > 0 {
			c.stacks[options[c.Core.Rand.Intn(n)]]++
		}
	}
	if c.Base.Cons >= 4 && c.Core.F >= c.energyReady {
		c.energyReady = c.Core.F + 360
		c.AddEnergy("Qingping C4", 5)
	}
	c.white++
	if c.white < 4 {
		return
	}
	c.white -= 4
	mult := skill[c.TalentLvlSkill()][1]
	if c.enhanced {
		mult += 6 // A4 adds 600% ATK to the next capture, before the per-target black stone.
		c.enhanced = false
	}
	if c.Base.Cons >= 2 {
		c.c2 = min(c.c2+1, 3)
	}
	c.Core.QueueAttack(info.AttackInfo{ActorIndex: c.Index(), Abil: capture, Mult: mult, AttackTag: attacks.AttackTagElementalArt,
		Element: attributes.Cryo, Durability: 25, ICDTag: attacks.ICDTagElementalArt, IsDeployable: true}, c.board, 0, 0)
}

func (c *char) Skill(p map[string]int) (action.Info, error) {
	v := skill[c.TalentLvlSkill()]
	duration := int(v[5] * 60)
	if c.Base.Cons >= 1 {
		duration += 360
	}
	c.board = combat.NewCircleHitOnTarget(c.Core.Combat.Player(), nil, 8)
	c.until = c.Core.F + duration
	c.captured = make(map[info.TargetKey]bool)
	c.white, c.c2, c.stacks, c.ready = 0, 0, [3]int{}, [2]int{}
	if c.Base.Cons >= 1 {
		end := c.until
		for delay := 180; delay < duration; delay += 180 {
			c.Core.Tasks.Add(func() {
				if c.until == end {
					c.place()
				}
			}, delay)
		}
	}
	c.Core.QueueAttack(info.AttackInfo{ActorIndex: c.Index(), Abil: "Qingping: Board", Mult: v[0], AttackTag: attacks.AttackTagElementalArt,
		Element: attributes.Cryo, Durability: 25, ICDTag: attacks.ICDTagElementalArt}, c.board, skillTiming.Hit, skillTiming.Hit, c.SkillParticleCB(p))
	c.SetCD(action.ActionSkill, int(v[6]*60))
	return skillTiming.Animation(action.SkillState), nil
}

func (c *char) Burst(map[string]int) (action.Info, error) {
	v := burst[c.TalentLvlBurst()]
	c.enhanced = c.Base.Ascension >= 4
	c.ConsumeEnergy(0)
	c.SetCD(action.ActionBurst, int(v[2]*60))
	c.Core.QueueAttack(info.AttackInfo{ActorIndex: c.Index(), Abil: "Qingping: Phoenix", Mult: v[0], AttackTag: attacks.AttackTagElementalBurst, Element: attributes.Cryo, Durability: 25}, combat.NewCircleHitOnTarget(c.Core.Combat.Player(), nil, 8), burstTiming.Hit, burstTiming.Hit)
	c.Core.Tasks.Add(func() {
		if c.Core.F < c.until && c.Core.Combat.Player().IsWithinArea(c.board) {
			for i := 0; i < int(v[1]); i++ {
				c.place()
			}
		}
	}, burstTiming.Hit)
	return burstTiming.Animation(action.BurstState), nil
}
