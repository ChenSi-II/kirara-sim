package ganyu

import (
	"github.com/genshinsim/gcsim/internal/frames"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/glog"
	"github.com/genshinsim/gcsim/pkg/core/info"
)

var burstFrames []int

const (
	burstStart     = 122
	icicleInterval = 18
	burstMarkKey   = "ganyu-burst-mark"
)

func init() {
	burstFrames = frames.InitAbilSlice(125) // Q -> D/J
	burstFrames[action.ActionAttack] = 124  // Q -> N1
	burstFrames[action.ActionAim] = 124     // Q -> CA, assumed
	burstFrames[action.ActionSkill] = 124   // Q -> E
	burstFrames[action.ActionSwap] = 122    // Q -> Swap
}

func (c *char) Burst(p map[string]int) (action.Info, error) {
	ai := info.AttackInfo{
		ActorIndex: c.Index(),
		Abil:       "Celestial Shower",
		AttackTag:  attacks.AttackTagElementalBurst,
		ICDTag:     attacks.ICDTagElementalBurst,
		ICDGroup:   attacks.ICDGroupDefault,
		StrikeType: attacks.StrikeTypeDefault,
		Element:    attributes.Cryo,
		Durability: 25,
		Mult:       shower[c.TalentLvlBurst()],
	}
	snap := c.Snapshot(&ai)

	c.Core.Status.Add("ganyuburst", 15*60+burstStart)

	burstArea := combat.NewCircleHitOnTarget(c.Core.Combat.Player(), nil, 10)
	giant := c.IsQixuan() && c.cryoCount == 1
	interval := icicleInterval
	if giant {
		// The preview only says "less often". Model one giant per six regular icicles.
		interval = p["giant_interval"]
		if interval <= 0 {
			interval = 6 * icicleInterval
		}
		ai.Abil = "Celestial Shower (Giant)"
		ai.Mult = giantIcicle[c.TalentLvlBurst()]
	}
	c.Core.Tasks.Add(func() { c.field = burstArea; c.fieldUntil = c.Core.F + 900 }, burstStart)
	for i := 0; i < 900; i += interval {
		c.Core.Tasks.Add(func() {
			enemy := c.Core.Combat.RandomEnemyWithinArea(burstArea, func(e info.Enemy) bool { return giant || !e.StatusIsActive(burstMarkKey) })
			var pos info.Point
			if enemy != nil {
				pos = enemy.Pos()
				if !giant {
					enemy.AddStatus(burstMarkKey, 87, true)
				}
			} else {
				pos = info.CalcRandomPointFromCenter(burstArea.Shape.Pos(), .5, 9.5, c.Core.Rand)
			}
			tick := snap
			if c.IsQixuan() && !giant {
				tick.Stats[attributes.DmgP] += float64(i/180) * float64(c.TalentLvlBurst()+1) * .01
			}
			c.Core.QueueAttackWithSnap(ai, tick, combat.NewCircleHitOnTarget(pos, nil, 2.5), 8)
		}, i+burstStart)
	}
	for i := 0; i < 900; i += 18 {
		c.Core.Tasks.Add(func() {
			if c.Base.Ascension >= 4 && c.Core.Combat.Player().IsWithinArea(burstArea) {
				for _, m := range c.Core.Player.Chars() {
					if c.IsQixuan() || m == c.Core.Player.ActiveChar() {
						m.AddStatBonus("ganyu-field", attributes.CryoP, .20, 18)
					}
					if c.IsQixuan() && m.IsQixuan() {
						m.AddElementalBonus("ganyu-field-elemental", .20, 18)
					}
				}
			}
			// c4 debuff tick
			if c.Base.Cons >= 4 {
				enemies := c.Core.Combat.EnemiesWithinArea(burstArea, nil)
				// increase stacks every 3s but apply c4 status on every tick
				// c4 lingers for 3s
				increase := i%180 == 0
				for _, e := range enemies {
					if !e.StatusIsActive(c4Key) || i == 0 {
						e.SetTag(c4Key, 0)
					}
					e.AddStatus(c4Key, c4Dur, true)
					if increase || e.GetTag(c4Key) == 0 {
						c4Stacks := min(e.GetTag(c4Key)+1, 5)
						e.SetTag(c4Key, c4Stacks)
						c.Core.Log.NewEvent(c4Key+" tick on enemy", glog.LogCharacterEvent, c.Index()).
							Write("stacks", c4Stacks).
							Write("enemy key", e.Key())
					}
				}
			}
		}, i+burstStart)
	}

	// add cooldown to sim
	c.SetCD(action.ActionBurst, 15*60)
	// use up energy
	c.ConsumeEnergy(3)

	return action.Info{
		Frames:          frames.NewAbilFunc(burstFrames),
		AnimationLength: burstFrames[action.InvalidAction],
		CanQueueAfter:   burstFrames[action.ActionSwap], // earliest cancel
		State:           action.BurstState,
	}, nil
}
