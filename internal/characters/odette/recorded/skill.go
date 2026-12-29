package recorded

import (
	"github.com/genshinsim/gcsim/internal/frames"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/info"
)

const (
	doubleKey = "odette-solo-dance-double"
	codaKey   = "odette-coda-ready"
)

func (c *char) Skill(map[string]int) (action.Info, error) {
	if c.StatusIsActive(codaKey) && c.StatusIsActive(doubleKey) {
		return c.coda()
	}
	lvl := c.TalentLvlSkill()
	ai := info.AttackInfo{ActorIndex: c.Index(), Abil: "Phantom Night Dancers", AttackTag: attacks.AttackTagElementalArt, ICDTag: attacks.ICDTagNone, ICDGroup: attacks.ICDGroupDefault, StrikeType: attacks.StrikeTypeDefault, Element: attributes.Cryo, Durability: 25, Mult: skillParam[0][lvl]}
	c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Core.Combat.PrimaryTarget(), nil, 4), 28, 28, c.skillParticle)
	c.summonDouble(int(skillParam[10][lvl]*60), false)
	c.AddStatus(codaKey, 6*60, true)
	c.SetCD(action.ActionSkill, int(skillParam[11][lvl]*60)+24)
	// Image 5 E1: hit 0.466s, end 0.766s; see PLACEHOLDER_FRAMES.md.
	f := frames.InitAbilSlice(46)
	return action.Info{Frames: frames.NewAbilFunc(f), AnimationLength: 46, CanQueueAfter: 28, State: action.SkillState}, nil
}

func (c *char) coda() (action.Info, error) {
	// Coda is available only during the six-second window created by E or Q.
	// The source table also gives Coda its own 15s cooldown; a new E/Q window
	// cannot bypass that cooldown.
	c.codaCooldownUntil = c.Core.F + int(skillParam[12][c.TalentLvlSkill()]*60) + 8
	c.DeleteStatus(codaKey)
	lvl := c.TalentLvlSkill()
	// BV1hUuo6uE3i 01:30, all times relative to E1 or Q. Only use
	// the measured variants when the action spacing agrees within 1f.
	elapsed := c.Core.F - c.doubleSrc
	duration := 82
	switch {
	case !c.doubleFromBurst && elapsed >= 46 && elapsed <= 47:
		c.replaceDouble(46, 1291, []int{161, 397, 631, 865, 1098}, []int{271, 507, 742, 976, 1207})
	case !c.doubleFromBurst && elapsed >= 132 && elapsed <= 134:
		duration = 84
		c.replaceDouble(133, 1297, []int{224, 414, 631, 863, 1098}, []int{307, 505, 736, 975, 1207})
	case c.doubleFromBurst && elapsed >= 109 && elapsed <= 110:
		c.replaceDouble(109, 1270, []int{201, 391, 610, 844, 1077}, []int{284, 485, 720, 953, 1188})
	}
	c.AddStatus("odette-double-enhanced", c.StatusDuration(doubleKey), false)
	// Image 5 E2 offsets are relative to E2 start, not the preceding E/Q.
	for _, hitmark := range []int{16, 26, 33} {
		ai := info.AttackInfo{ActorIndex: c.Index(), Abil: "Coda at Dawn's Tolling", AttackTag: attacks.AttackTagElementalArt, ICDTag: attacks.ICDTagOdetteDanceDuo, ICDGroup: attacks.ICDGroupOdetteDanceDuo, StrikeType: attacks.StrikeTypeDefault, Element: attributes.Cryo, Durability: 25, Mult: skillParam[1][lvl]}
		c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Core.Combat.Player(), nil, 4), hitmark, hitmark, c.skillParticle)
	}
	final := c.stellarAttack("Coda Finale", skillParam[2][lvl], skillParam[3][lvl], attacks.AttackTagReactionStarSuperconduct)
	c.Core.QueueAttack(final, combat.NewCircleHitOnTarget(c.Core.Combat.Player(), nil, 5), 66, 66, c.skillParticle)
	if c.Base.Cons >= 1 {
		extra := c.stellarAttack("Coda Finale (C1)", 3, 4.5, attacks.AttackTagReactionStarSuperconduct)
		c.Core.QueueAttack(extra, combat.NewCircleHitOnTarget(c.Core.Combat.Player(), nil, 5), 66, 66, c.skillParticle)
	}
	f := frames.InitAbilSlice(duration)
	return action.Info{Frames: frames.NewAbilFunc(f), AnimationLength: duration, CanQueueAfter: 70, State: action.SkillState}, nil
}

func (c *char) replaceDouble(offset, end int, plume, wing []int) {
	origin := c.Core.F - offset
	c.doubleTimeline++
	c.scheduleDoubleHits(origin, plume, wing)
	c.AddStatus(doubleKey, origin+end-c.Core.F, false)
}

func (c *char) summonDouble(dur int, fromBurst bool) {
	refresh := fromBurst && c.StatusIsActive(doubleKey)
	upgraded := refresh && c.StatusIsActive("odette-double-enhanced")
	if !refresh {
		c.DeleteStatus("odette-double-enhanced")
	}
	c.doubleSrc = c.Core.F
	c.doubleTimeline++
	c.doubleFromBurst = fromBurst
	src := c.doubleSrc
	timeline := c.doubleTimeline
	// Image 5 standalone E and Q columns. Plume and Wing are alternating
	// attacks with roughly a four-second cycle for each, not 90-frame ticks.
	// The diagram's paired stellar hits occur at the same timestamp.
	plume := []int{164, 395, 631, 864, 1097}
	wing := []int{269, 507, 741, 974, 1206}
	startup := 89 // E double disappears at 21.483s after a 20s lifetime.
	spawnDelay := 0
	if fromBurst {
		plume = []int{257, 490, 723, 958, 1191}
		wing = []int{363, 598, 831, 1068}
		startup = 72 // Q double disappears at 21.200s.
		if !refresh {
			spawnDelay = 48 // Image 5: standalone Q brings out the double at 0.800s.
		}
	}
	// A recast can replace this schedule, but never summons a second double.
	c.QueueCharTask(func() {
		if c.doubleTimeline != timeline {
			return
		}
		c.AddStatus(doubleKey, dur+startup-spawnDelay, false)
		if upgraded {
			c.AddStatus("odette-double-enhanced", c.StatusDuration(doubleKey), false)
		}
		c.grantSplendor(src, refresh)
	}, spawnDelay)
	c.scheduleDoubleHits(c.Core.F, plume, wing)
}

func (c *char) scheduleDoubleHits(origin int, plume, wing []int) {
	for _, hitmark := range plume {
		if delay := origin + hitmark - c.Core.F; delay >= 0 {
			c.QueueCharTask(c.doubleTick(c.doubleSrc, c.doubleTimeline, true), delay)
		}
	}
	for _, hitmark := range wing {
		if delay := origin + hitmark - c.Core.F; delay >= 0 {
			c.QueueCharTask(c.doubleTick(c.doubleSrc, c.doubleTimeline, false), delay)
		}
	}
}

func (c *char) doubleTick(src, timeline int, plume bool) func() {
	return func() {
		if src != c.doubleSrc || timeline != c.doubleTimeline || !c.StatusIsActive(doubleKey) {
			return
		}
		lvl := c.TalentLvlSkill()
		name, normal, conduct, swirl := "Wing", skillParam[7][lvl], skillParam[8][lvl], skillParam[9][lvl]
		if plume {
			name, normal, conduct, swirl = "Plume", skillParam[4][lvl], skillParam[5][lvl], skillParam[6][lvl]
		}
		ai := info.AttackInfo{ActorIndex: c.Index(), Abil: "Dance Double " + name, AttackTag: attacks.AttackTagElementalArt, ICDTag: attacks.ICDTagNone, ICDGroup: attacks.ICDGroupDefault, StrikeType: attacks.StrikeTypeDefault, Element: attributes.Cryo, Durability: 25, Mult: normal}
		c.Core.QueueAttack(ai, combat.NewCircleHitOnTarget(c.Core.Combat.PrimaryTarget(), nil, 3), 0, 0)
		if c.StatusIsActive("odette-double-enhanced") && (c.SuperconductRadiance() || c.DiffusionRadiance()) {
			star := c.stellarAttack("Dance Double "+name+" Stellar", conduct, swirl, attacks.AttackTagElementalArt)
			c.Core.QueueAttack(star, combat.NewCircleHitOnTarget(c.Core.Combat.PrimaryTarget(), nil, 3), 0, 0)
		}
	}
}

func (c *char) stellarAttack(name string, conduct, swirl float64, fallback attacks.AttackTag) info.AttackInfo {
	ai := info.AttackInfo{ActorIndex: c.Index(), Abil: name, AttackTag: fallback, ICDTag: attacks.ICDTagNone, ICDGroup: attacks.ICDGroupDefault, StrikeType: attacks.StrikeTypeDefault, Element: attributes.Cryo, Mult: conduct}
	if c.SuperconductRadiance() {
		ai.AttackTag = attacks.AttackTagReactionStarSuperconduct
	}
	if !c.SuperconductRadiance() && c.DiffusionRadiance() {
		ai.AttackTag, ai.Mult = attacks.AttackTagDirectStellarSwirl, swirl
	}
	return ai
}

func (c *char) skillParticle(a info.AttackCB) {
	if a.Target.Type() == info.TargettableEnemy && c.StatusDuration("odette-particle-icd") == 0 {
		c.AddStatus("odette-particle-icd", 12*60, false)
		c.Core.QueueParticle(c.Base.Key.String(), 5, attributes.Cryo, c.ParticleDelay)
	}
}
