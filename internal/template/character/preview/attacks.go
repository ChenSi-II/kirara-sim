// Package preview provides estimated frames and hitboxes for the two
// 7.3.50 attack chains until frame recordings become available.
package preview

import (
	"fmt"
	"slices"

	"github.com/genshinsim/gcsim/internal/frames"
	tmpl "github.com/genshinsim/gcsim/internal/template/character"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player"
)

// Motion stores the impact offset separately from the earliest transition
// to each next action. All offsets are in frames at 60 FPS.
type Motion struct {
	Hit      int
	recovery []int
}

func NewMotion(hit, length int, cancels map[action.Action]int) Motion {
	f := frames.InitAbilSlice(length)
	for next, delay := range cancels {
		f[next] = delay
	}
	return Motion{Hit: hit, recovery: f}
}

func (m Motion) Animation(state action.AnimationState) action.Info {
	return action.Info{
		Frames:          frames.NewAbilFunc(m.recovery),
		AnimationLength: m.recovery[action.InvalidAction],
		CanQueueAfter:   slices.Min(m.recovery),
		State:           state,
	}
}

type Normal struct {
	hits     []int
	recovery []int
	hitlag   float64
}

// NewNormal takes the release frames, then the next normal, charged and
// full animation timings. Hitlag applies only to the last strike of a step.
func NewNormal(hits []int, next, charged, length int, hitlag float64) Normal {
	f := frames.InitNormalCancelSlice(hits[len(hits)-1], length)
	f[action.ActionAttack] = next
	f[action.ActionCharge] = charged
	return Normal{hits: hits, recovery: f, hitlag: hitlag}
}

type Timing struct {
	Normals      []Normal
	Travel       int
	Charged      Motion
	ChargeWindup int
	Plunges      [2]Motion
	XingqiuDelay int
}

type Chain struct {
	*tmpl.Character
	Table   *[15][]float64
	Element attributes.Element
	Timing  *Timing
}

func (c *Chain) AnimationStartDelay(k info.AnimationDelayKey) int {
	if k == info.AnimationXingqiuN0StartDelay {
		return c.Timing.XingqiuDelay
	}
	return c.Character.AnimationStartDelay(k)
}

func (c *Chain) hit(name string, tag attacks.AttackTag, idx, release, travel int, hitlag float64) {
	a := info.AttackInfo{ActorIndex: c.Index(), Abil: name, AttackTag: tag, Mult: c.Table[c.TalentLvlAttack()][idx], Element: c.Element, Durability: 25, IgnoreInfusion: c.Element != attributes.Physical}
	pattern := combat.NewCircleHitOnTarget(c.Core.Combat.Player(), info.Point{Y: 1}, 2.5)
	switch tag {
	case attacks.AttackTagNormal:
		a.ICDTag = attacks.ICDTagNormalAttack
		if c.Element == attributes.Physical {
			a.HitlagFactor = .01
			a.HitlagHaltFrames = hitlag
			a.CanBeDefenseHalted = hitlag > 0
			c.QueueCharTask(func() { c.Core.QueueAttack(a, pattern, 0, 0) }, release)
			return
		}
		pattern = combat.NewSingleTargetHit(c.Core.Combat.PrimaryTarget().Key())
	case attacks.AttackTagExtra:
		if c.Element != attributes.Physical {
			pattern = combat.NewCircleHitOnTarget(c.Core.Combat.PrimaryTarget(), nil, 3)
		}
	case attacks.AttackTagPlunge:
		a.StrikeType = attacks.StrikeTypeBlunt
		pattern = combat.NewCircleHitOnTarget(c.Core.Combat.Player(), nil, 4)
		if idx == c.NormalHitNum+2 {
			a.Durability = 0
			pattern = combat.NewCircleHitOnTarget(c.Core.Combat.Player(), nil, 1)
		}
	}
	c.Core.QueueAttack(a, pattern, release, release+travel)
}

func (c *Chain) Attack(p map[string]int) (action.Info, error) {
	i := c.NormalCounter
	n := c.Timing.Normals[i]
	speed := c.Stat(attributes.AtkSpd)
	travel := c.Timing.Travel
	if v, ok := p["travel"]; ok && travel > 0 {
		travel = max(0, v)
	}
	name := fmt.Sprintf("Normal %d", i+1)
	for j, offset := range n.hits {
		var hitlag float64
		if j == len(n.hits)-1 {
			hitlag = n.hitlag
		}
		c.hit(name, attacks.AttackTagNormal, i, frames.AtkSpdAdjust(offset, speed), travel, hitlag)
	}
	c.AdvanceNormalIndex()
	return action.Info{
		Frames:          func(next action.Action) int { return frames.AtkSpdAdjust(n.recovery[next], speed) },
		AnimationLength: frames.AtkSpdAdjust(n.recovery[action.InvalidAction], speed),
		CanQueueAfter:   frames.AtkSpdAdjust(slices.Min(n.recovery), speed),
		State:           action.NormalAttackState,
	}, nil
}

func (c *Chain) ChargeAttack(map[string]int) (action.Info, error) {
	m := c.Timing.Charged
	skip := 0
	switch c.Core.Player.CurrentState() {
	case action.NormalAttackState, action.ChargeAttackState:
		skip = c.Timing.ChargeWindup
	}
	c.hit("Charged Attack", attacks.AttackTagExtra, c.NormalHitNum, m.Hit-skip, 0, 0)
	anim := m.Animation(action.ChargeAttackState)
	if skip > 0 {
		anim.Frames = frames.NewAbilFuncWithOffset(m.recovery, -skip)
		anim.AnimationLength -= skip
		anim.CanQueueAfter -= skip
	}
	return anim, nil
}

func (c *Chain) ActionStam(a action.Action, p map[string]int) float64 {
	if a == action.ActionCharge {
		return c.Table[c.TalentLvlAttack()][c.NormalHitNum+1]
	}
	return c.Character.ActionStam(a, p)
}

func (c *Chain) plunge(p map[string]int, height int) (action.Info, error) {
	if c.Core.Player.Airborne() == player.Grounded {
		return action.Info{}, fmt.Errorf("%s_plunge can only be used while airborne", [2]string{"low", "high"}[height])
	}
	c.Core.Player.SetAirborne(player.Grounded)
	m := c.Timing.Plunges[height]
	if p["collision"] > 0 {
		// Both reference characters use a common offset for low and high collisions.
		c.hit("Plunge Collision", attacks.AttackTagPlunge, c.NormalHitNum+2, c.Timing.Plunges[0].Hit-6, 0, 0)
	}
	c.hit("Plunge", attacks.AttackTagPlunge, c.NormalHitNum+3+height, m.Hit, 0, 0)
	return m.Animation(action.PlungeAttackState), nil
}

func (c *Chain) LowPlungeAttack(p map[string]int) (action.Info, error) { return c.plunge(p, 0) }

func (c *Chain) HighPlungeAttack(p map[string]int) (action.Info, error) { return c.plunge(p, 1) }
