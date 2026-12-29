package reactable

import (
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/glog"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

// BeaconField is a single moving Polestar Field, independent of the prism
// gadget. See 7.2.54 hyperlink 11360001 and tutorial 1048. The field stores
// elemental applications and releases them every 4s even without a prism.
// Mitya's kit treats the party and enemies as nearby.
type BeaconField struct {
	core       *core.Core
	generation int
	expires    int
	layers     int
	bonusUntil int
}

const beaconBonusKey = PolestarFieldKey + "-beacon-bonus"

func (b *BeaconField) Init(c *core.Core) {
	b.core = c
	c.StarReactions.BeaconSuperconduct = true
	c.Events.Subscribe(event.OnElementApplied, func(args ...any) {
		if c.F >= b.expires || args[0].(info.Target).Type() != info.TargettableEnemy {
			return
		}
		if recordPolestarApplication(c, &args[1].(*info.AttackEvent).Info) {
			b.layers = min(b.layers+1, sscMaxStacks)
		}
	}, "mitya-polestar-field")
}

// Sync follows the last beacon's lifetime. A refresh must not reset the
// clock or the stored energy. A separate field starts collecting from zero.
func (b *BeaconField) Sync(remaining int) {
	c := b.core
	state := &c.StarReactions
	if b.expires > 0 && c.F >= b.expires && remaining > 0 {
		// The new beacon arrived before the old expiry task this frame.
		b.Sync(0)
	}
	if remaining <= 0 {
		if b.expires == 0 {
			return
		}
		b.generation++
		b.layers, b.expires = 0, 0
		state.SuperconductActive = false
		for _, ch := range c.Player.Chars() {
			ch.DeleteStatus(PolestarFieldKey)
			ch.DeleteStatus(sscStackICDKey)
			ch.DeleteStatMod(beaconBonusKey)
		}
		for _, t := range c.Combat.Enemies() {
			if e, ok := t.(info.Enemy); ok {
				e.DeleteResistMod(StellarConductShredKey)
			}
		}
		return
	}

	refresh := b.expires > 0
	b.expires = c.F + remaining
	for _, ch := range c.Player.Chars() {
		ch.AddStatus(PolestarFieldKey, remaining, false)
	}
	for _, t := range c.Combat.Enemies() {
		e, ok := t.(info.Enemy)
		if !ok {
			continue
		}
		e.AddResistMod(info.ResistMod{
			Base: modifier.NewBase(StellarConductShredKey, remaining),
			Ele:  attributes.Physical, Value: -.4,
		})
	}
	if refresh {
		return
	}
	state.SuperconductActive = true
	// No prism is created. Only the periodic settlements gain Anastasya's layer.
	if b.bonusUntil <= c.F {
		state.SuperconductCoefficient = 1
	}
	b.applyElementalBonus(0)
	gen := b.generation
	var release func()
	release = func() {
		if gen != b.generation || c.F >= b.expires {
			return
		}
		n := b.layers
		b.layers = 0
		if state.PrismImmediateSettlement {
			n = min(n+1, sscMaxStacks)
		}
		b.settle(n)
		c.Tasks.Add(release, sscThinkInterval)
	}
	c.Tasks.Add(release, sscThinkInterval)
}

// The released reaction coefficient lasts four seconds (tutorial 1048).
// Unlike the field's proximity effects, it can outlive the last beacon.
func (b *BeaconField) settle(n int) {
	c := b.core
	c.StarReactions.SuperconductCoefficient = StellarconductMult[n]
	for _, ch := range c.Player.Chars() {
		ch.SetTag(PolestarFieldStacksKey, n)
	}
	b.bonusUntil = c.F + sscThinkInterval
	c.Tasks.Add(func() {
		if c.F < b.bonusUntil {
			return
		}
		c.StarReactions.SuperconductCoefficient = 1
		for _, ch := range c.Player.Chars() {
			ch.RemoveTag(PolestarFieldStacksKey)
		}
	}, sscThinkInterval)
	b.applyElementalBonus(n)
	c.Log.NewEvent("beacon field settled", glog.LogElementEvent, -1).
		Write("stacks", n).Write("coefficient", StellarconductMult[n]).
		Write("elemental_bonus", stellarConductBuff[n]+c.StarReactions.PolestarBonus)
}

func (b *BeaconField) applyElementalBonus(n int) {
	c := b.core
	buff := make([]float64, attributes.EndStatType)
	bonus := stellarConductBuff[n] + c.StarReactions.PolestarBonus
	buff[attributes.CryoP], buff[attributes.ElectroP] = bonus, bonus
	for _, ch := range c.Player.Chars() {
		ch.AddStatMod(character.StatMod{
			Base:         modifier.NewBase(beaconBonusKey, sscBuffDur),
			AffectedStat: attributes.NoStat,
			Amount:       func() []float64 { return buff },
		})
	}
}
