package reactable

import (
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/glog"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/gadget"
	"github.com/genshinsim/gcsim/pkg/modifier"
)

const (
	PolestarFieldStacksKey = PolestarFieldKey + "-stacks"
	sscReleaseUntilKey     = PolestarFieldKey + "-release-until"
	sscRecordKey           = PolestarFieldKey + "-recorded"
	sscFieldDur            = 6 * 60
	sscStackICDKey         = PolestarFieldKey + "-icd"
	sscStackICDDur         = 0.1 * 60
	sscMaxStacks           = 12
	sscThinkInterval       = 4 * 60
	sscBuffDur             = sscThinkInterval + 1 // one frame higher so it isn't constantly expiring and then reapplying on the same frame
)

var stellarConductBuff = []float64{
	0.2,
	0.29,
	0.3,
	0.31,
	0.32,
	0.33,
	0.34,
	0.35,
	0.36,
	0.37,
	0.38,
	0.39,
	0.4,
}

type PolestarField struct {
	*gadget.Gadget
	mCryo     []float64
	mElectro  []float64
	fieldArea info.AttackPattern
}

// A field records one successful Cryo/Electro application per actor per
// 0.1s. Multiple targets and zero-gauge Stellar damage don't add layers.
func recordPolestarApplication(c *core.Core, ai *info.AttackInfo) bool {
	if (ai.Element != attributes.Electro && ai.Element != attributes.Cryo) || ai.Durability <= info.ZeroDur {
		return false
	}
	if ai.ActorIndex < 0 || ai.ActorIndex >= len(c.Player.Chars()) {
		return false
	}
	ch := c.Player.ByIndex(ai.ActorIndex)
	if ch.StatusIsActive(sscStackICDKey) {
		return false
	}
	ch.AddStatus(sscStackICDKey, sscStackICDDur, true)
	return true
}

func (r *Reactable) newPolestarField() *PolestarField {
	p := &PolestarField{}

	p.Gadget = gadget.New(r.core, r.core.Combat.Player().Pos(), 1, info.GadgetTypPolestarField)
	p.ThinkInterval = sscThinkInterval
	p.Duration = sscFieldDur
	p.mCryo = make([]float64, attributes.EndStatType)
	p.mElectro = make([]float64, attributes.EndStatType)
	p.OnThinkInterval = func() { p.refreshBuffs(true) }
	p.OnKill = p.unsub
	p.OnExpiry = p.unsub
	p.fieldArea = combat.NewCircleHitOnTarget(p, nil, 15) // R15 shape for the field
	p.Core.Events.Subscribe(event.OnElementApplied, func(args ...any) {
		target := args[0].(info.Target)
		if target.Type() != info.TargettableEnemy {
			return
		}

		if !target.IsWithinArea(p.fieldArea) {
			return
		}

		if !recordPolestarApplication(p.Core, &args[1].(*info.AttackEvent).Info) {
			return
		}

		p.Core.Flags.Custom[sscRecordKey] = min(p.Core.Flags.Custom[sscRecordKey]+1, sscMaxStacks)
		p.Core.Log.NewEvent("Adding polestar field stored stacks", glog.LogElementEvent, -1).Write("new_stacks", int(p.Core.Flags.Custom[sscRecordKey]))
	}, p.subscriptionKey())

	p.refreshBuffs(p.Core.StarReactions.PrismImmediateSettlement)

	r.core.Combat.AddGadget(p)
	return p
}

func (p *PolestarField) HandleAttack(atk *info.AttackEvent) float64 { return 0 }

func (p *PolestarField) resetDuration() {
	p.Duration = sscFieldDur
}

func (p *PolestarField) subscriptionKey() string {
	return "stellarconduct-hook-" + p.Pos().String()
}

func (p *PolestarField) unsub() {
	p.Core.Events.Unsubscribe(event.OnElementApplied, p.subscriptionKey())
	// A new prism starts a fresh period, even if this one expired mid-cycle.
	p.Core.Flags.Custom[sscRecordKey] = 0
	// Proximity effects end with the prism. The last released coefficient
	// has a separate four-second lifetime (tutorial 1048).
	for _, ch := range p.Core.Player.Chars() {
		ch.DeleteStatus(PolestarFieldKey)
		ch.DeleteStatus(sscStackICDKey)
		ch.DeleteStatMod(PolestarFieldKey + "-cryo")
		ch.DeleteStatMod(PolestarFieldKey + "-electro")
	}
	for _, t := range p.Core.Combat.Enemies() {
		if e, ok := t.(info.Enemy); ok {
			e.DeleteResistMod(StellarConductShredKey)
		}
	}
}

func (p *PolestarField) refreshBuffs(settle bool) {
	oldStacks := int(p.Core.Flags.Custom[PolestarFieldStacksKey])
	newStacks := int(p.Core.Flags.Custom[sscRecordKey])
	// Anastasya adds one stack on creation and each periodic settlement.
	// Refreshing the field's duration does not start another period.
	if p.Core.StarReactions.PrismImmediateSettlement {
		newStacks = min(sscMaxStacks, newStacks+1)
	}
	if settle {
		c := p.Core
		until := c.F + sscThinkInterval
		c.Flags.Custom[PolestarFieldStacksKey] = float64(newStacks)
		c.Flags.Custom[sscReleaseUntilKey] = float64(until)
		c.Tasks.Add(func() {
			if int(c.Flags.Custom[sscReleaseUntilKey]) != until {
				return // A newer settlement has replaced this one.
			}
			c.Flags.Custom[PolestarFieldStacksKey] = 0
			for _, ch := range c.Player.Chars() {
				ch.RemoveTag(PolestarFieldStacksKey)
			}
		}, sscThinkInterval)
	}
	p.Core.Flags.Custom[sscRecordKey] = 0
	p.Core.Log.NewEvent("Updating polestar field buff stacks", glog.LogElementEvent, -1).Write("old_stacks", oldStacks).Write("new_stacks", newStacks)

	for _, e := range p.Core.Combat.EnemiesWithinArea(p.fieldArea, nil) {
		e.AddResistMod(info.ResistMod{
			Base:  modifier.NewBaseWithHitlag(StellarConductShredKey, sscBuffDur),
			Ele:   attributes.Physical,
			Value: -0.40,
		})
	}

	if !p.Core.Combat.Player().IsWithinArea(p.fieldArea) {
		return
	}
	for _, char := range p.Core.Player.Chars() {
		char.AddStatMod(character.StatMod{
			Base:         modifier.NewBaseWithHitlag(PolestarFieldKey+"-cryo", sscBuffDur),
			AffectedStat: attributes.CryoP,
			Amount: func() []float64 {
				if !char.StatusIsActive(PolestarFieldKey) {
					return nil
				}

				buff := stellarConductBuff[newStacks] + p.Core.StarReactions.PolestarBonus
				p.mCryo[attributes.CryoP] = buff
				return p.mCryo
			},
		})

		char.AddStatMod(character.StatMod{
			Base:         modifier.NewBaseWithHitlag(PolestarFieldKey+"-electro", sscBuffDur),
			AffectedStat: attributes.ElectroP,
			Amount: func() []float64 {
				if !char.StatusIsActive(PolestarFieldKey) {
					return nil
				}

				buff := stellarConductBuff[newStacks] + p.Core.StarReactions.PolestarBonus
				p.mElectro[attributes.ElectroP] = buff
				return p.mElectro
			},
		})

		char.AddStatus(PolestarFieldKey, sscBuffDur, true)
		if settle {
			char.SetTag(PolestarFieldStacksKey, newStacks)
		}
	}
}

func (p *PolestarField) Tick() {
	p.Gadget.Tick()
}
