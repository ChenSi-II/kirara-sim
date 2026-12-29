package character

import (
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/reactable"
)

const DiffusionRadianceKey = "stellar-diffusion-radiance"

// InitStellarRadiance is for characters with an intrinsic Stellar kit. The
// shared vortex is not their Radiance timer. Vodyanitsa extends the timer only
// when her A1 and Song are active when the reaction occurs.
func (c *Character) InitStellarRadiance() {
	// All three intrinsic dual enablers use the same prism and vortex, even
	// when using the recorded action timings. Mitya's beacon takes priority.
	c.Core.Flags.Custom[reactable.StellarConductEnableKey] = 1
	c.Core.Flags.Custom[reactable.StellarSwirlEnableKey] = 1
	c.Enhanced = true
	c.superconductPriority = true
	c.Core.Events.Subscribe(event.OnStarDiffusion, func(...any) {
		duration := 8 * 60
		for _, ally := range c.Core.Player.Chars() {
			if ally.Base.Key == keys.Vodyanitsa && ally.Base.Ascension >= 1 && ally.StatusIsActive("vodyanitsa-microphone-summon") {
				duration += 4 * 60
				break
			}
		}
		c.AddStatus(DiffusionRadianceKey, duration, true)
	}, c.Base.Key.String()+"-intrinsic-radiance")
}

// Enhanced is opt-out, like the existing hexerei parameter. It controls the
// additional kit; the two Radiance states still require their actual triggers.
func (c *Character) SetEnhanced(p info.CharacterProfile) {
	value, exists := p.Params["enhanced"]
	c.Enhanced = !exists || value != 0
}

func (c *Character) InitDiffusionRadiance(superconductPriority bool) {
	if !c.Enhanced {
		return
	}
	c.superconductPriority = superconductPriority
	c.Core.Events.Subscribe(event.OnStarDiffusion, func(...any) {
		c.AddStatus(DiffusionRadianceKey, 8*60, true)
	}, c.Base.Key.String()+"-diffusion-radiance")
}

func (c *Character) SuperconductRadiance() bool {
	return c.Enhanced && (c.Core.StarReactions.SuperconductActive || c.StatusIsActive(reactable.PolestarFieldKey))
}
func (c *Character) DiffusionRadiance() bool {
	return c.Enhanced && c.StatusIsActive(DiffusionRadianceKey) && !(c.superconductPriority && c.SuperconductRadiance())
}
func (c *Character) StellarRadiance() bool { return c.SuperconductRadiance() || c.DiffusionRadiance() }

func IsStarDiffusion(tag attacks.AttackTag) bool {
	return tag == attacks.AttackTagReactionStellarSwirl || tag == attacks.AttackTagReactionStarDiffusionAnemo || tag == attacks.AttackTagReactionStarDiffusionCryo
}

// AddStarDamageMod applies a modifier before calculation to both talent hits
// and individual Star Diffusion contributions. The final diffusion packet
// already contains those contributions and must not receive the modifier twice.
func (c *Character) AddStarDamageMod(key string, apply func(*info.AttackEvent)) {
	c.Core.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
		atk := args[1].(*info.AttackEvent)
		if atk.Info.IsDirectStarDamage() {
			apply(atk)
		}
	}, key)
	c.Core.Events.Subscribe(event.OnStarReactionAttack, func(args ...any) {
		atk := args[1].(*info.AttackEvent)
		if atk.Info.AttackTag.IsStellar() {
			apply(atk)
		}
	}, key)
}

func (c *Character) RadiantReaction(tag attacks.AttackTag) bool {
	if c.SuperconductRadiance() && (tag == attacks.AttackTagSuperconductDamage || tag == attacks.AttackTagReactionStarSuperconduct) {
		return true
	}
	return c.DiffusionRadiance() && (tag == attacks.AttackTagSwirlCryo || IsStarDiffusion(tag))
}
