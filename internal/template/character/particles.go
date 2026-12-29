package character

import (
	"github.com/genshinsim/gcsim/pkg/core/info"
)

// SkillParticleCB lets preview kits use a supplied observation until their particle data is available.
func (c *Character) SkillParticleCB(p map[string]int) info.AttackCBFunc {
	return c.SkillParticleCBWithICD(p, 0, 0)
}

// SkillParticleCBWithICD shares the particle cooldown across skill branches.
// A cast that misses every enemy does not start the cooldown.
func (c *Character) SkillParticleCBWithICD(p map[string]int, count, icd int) info.AttackCBFunc {
	if override, ok := p["particles"]; ok {
		count = override
	}
	delay, ok := p["particle_delay"]
	if !ok {
		delay = c.ParticleDelay
	}
	return func(hit info.AttackCB) {
		if count <= 0 || hit.Target.Type() != info.TargettableEnemy {
			return
		}
		if icd > 0 {
			const key = "skill-particle-icd"
			if c.StatusDuration(key) > 0 {
				return
			}
			c.AddStatus(key, icd, false)
		}
		c.Core.QueueParticle(c.Base.Key.String(), float64(count), c.Base.Element, max(0, delay))
		count = 0
	}
}
