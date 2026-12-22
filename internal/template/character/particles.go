package character

import (
	"github.com/genshinsim/gcsim/pkg/core/info"
)

// SkillParticleCB lets preview kits use a supplied observation until their particle data is available.
func (c *Character) SkillParticleCB(p map[string]int) info.AttackCBFunc {
	count := p["particles"]
	delay, ok := p["particle_delay"]
	if !ok {
		delay = c.ParticleDelay
	}
	return func(hit info.AttackCB) {
		if count <= 0 || hit.Target.Type() != info.TargettableEnemy {
			return
		}
		c.Core.QueueParticle(c.Base.Key.String(), float64(count), c.Base.Element, max(0, delay))
		count = 0
	}
}
