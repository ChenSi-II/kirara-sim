package zhongli

import (
	"math"
	"slices"

	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/construct"
	"github.com/genshinsim/gcsim/pkg/core/glog"
	"github.com/genshinsim/gcsim/pkg/core/info"
)

const particleICDKey = "zhongli-particle-icd"

func (c *char) newStele(dur, destroyAfter int) {
	player := c.Core.Combat.Player()
	c.spawnStele(info.CalcOffsetPoint(player.Pos(), info.Point{Y: 3}, player.Direction()), dur, destroyAfter)
}

func (c *char) spawnStele(stelePos info.Point, dur, destroyAfter int) {
	flat := c.a4Skill()
	// deal damage when created
	ai := info.AttackInfo{
		ActorIndex: c.Index(),
		Abil:       "Stone Stele (Initial)",
		AttackTag:  attacks.AttackTagElementalArt,
		ICDTag:     attacks.ICDTagElementalArt,
		ICDGroup:   attacks.ICDGroupDefault,
		StrikeType: attacks.StrikeTypeBlunt,
		PoiseDMG:   200,
		Element:    attributes.Geo,
		Durability: 50,
		Mult:       skill[c.TalentLvlSkill()],
		FlatDmg:    flat,
	}
	steleDir := c.Core.Combat.Player().Direction()
	c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(stelePos, nil, 2), 0, 0, c.particleCB())

	// C2 creates two steles on the same frame. Keep their keys distinct
	// from each other and from constructs keyed by a signed frame number.
	c.steleSerial++
	con := &stoneStele{
		src:    math.MinInt + c.steleSerial,
		expiry: c.Core.F + dur,
		c:      c,
		dir:    steleDir,
		pos:    stelePos,
	}

	existing, _ := c.Core.Constructs.ConstructsByType(construct.GeoConstructZhongliSkill)
	num := len(existing)
	if num >= c.maxStele {
		c.Core.Constructs.Destroy(existing[0].Key())
	}
	c.Core.Constructs.New(con, false)

	c.steleCount = c.Core.Constructs.CountByType(construct.GeoConstructZhongliSkill)

	c.Core.Log.NewEvent(
		"Stele added",
		glog.LogCharacterEvent,
		c.Index(),
	).
		Write("orig_count", num).
		Write("cur_count", c.steleCount).
		Write("next_tick", c.Core.F+120)

	// Snapshot buffs for resonance ticks
	aiSnap := info.AttackInfo{
		ActorIndex: c.Index(),
		Abil:       "Stone Stele (Tick)",
		AttackTag:  attacks.AttackTagElementalArt,
		ICDTag:     attacks.ICDTagElementalArt,
		ICDGroup:   attacks.ICDGroupDefault,
		StrikeType: attacks.StrikeTypeBlunt,
		PoiseDMG:   0,
		Element:    attributes.Geo,
		Durability: 25,
		Mult:       skillTick[c.TalentLvlSkill()],
		FlatDmg:    flat,
	}
	snap := c.Snapshot(&aiSnap)
	steleSnapshot := info.AttackEvent{
		Info:        aiSnap,
		Snapshot:    snap,
		SourceFrame: c.Core.F,
	}

	if destroyAfter > 0 && destroyAfter < dur {
		c.Core.Tasks.Add(func() {
			if c.Core.Constructs.Destroy(con.src) && c.MinorRite {
				c.shadows = append(c.shadows, con)
			}
		}, destroyAfter)
	}
	c.Core.Tasks.Add(c.resonance(con.Key(), steleSnapshot), 120)
}

func (c *char) resonance(src int, ae info.AttackEvent) func() {
	return func() {
		c.Core.Log.NewEvent("Stele checking for tick", glog.LogCharacterEvent, c.Index()).
			Write("src", src).
			Write("char", c.Index())
		steles, others := c.steles()
		if !slices.ContainsFunc(steles, func(s construct.Construct) bool { return s.Key() == src }) {
			return
		}
		c.Core.Log.NewEvent("Stele ticked", glog.LogCharacterEvent, c.Index()).
			Write("next expected", c.Core.F+120).
			Write("src", src).
			Write("char", c.Index())

		// Use snapshot for damage

		boxOffset := info.Point{Y: -4}
		boxSize := 8.0
		boxSizeSquared := boxSize * boxSize

		ai := ae.Info
		snap := ae.Snapshot

		if c.MinorRite {
			c.specialResonance(steles)
		}

		particleCB := c.particleCB()
		for _, s := range steles {
			// skip other stele
			if s.Key() != src {
				continue
			}
			steleDir := s.Direction()
			stelePos := s.Pos()

			// get all constructs except for the steles within radius 8 of each stele for resonance purposes
			var resonanceConstructs []construct.Construct
			for _, con := range others {
				if con.Pos().Sub(stelePos).MagnitudeSquared() > boxSizeSquared {
					continue
				}
				resonanceConstructs = append(resonanceConstructs, con)
			}

			// queue stele attack
			steleAttackPos := info.CalcOffsetPoint(stelePos, boxOffset, steleDir)
			c.Core.QueueAttackWithSnap(ai, snap, combat.NewBoxHitOnTarget(steleAttackPos, nil, boxSize, boxSize), 0, particleCB)

			// queue resonance attacks
			for _, con := range resonanceConstructs {
				resonanceAttackPos := info.CalcOffsetPoint(con.Pos(), boxOffset, con.Direction())
				c.Core.QueueAttackWithSnap(ai, snap, combat.NewBoxHitOnTarget(resonanceAttackPos, nil, boxSize, boxSize), 0, particleCB)
			}
		}
		c.Core.Tasks.Add(c.resonance(src, ae), 120)
	}
}

func (c *char) particleCB() info.AttackCBFunc {
	return func(a info.AttackCB) {
		if a.Target.Type() != info.TargettableEnemy {
			return
		}
		if c.StatusIsActive(particleICDKey) {
			return
		}
		c.AddStatus(particleICDKey, 1.5*60, true)
		if c.Core.Rand.Float64() < 0.5 {
			c.Core.QueueParticle(c.Base.Key.String(), 1, attributes.Geo, c.ParticleDelay) // TODO: this used to be +20
		}
	}
}
