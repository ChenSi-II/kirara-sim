package characters

import (
	"testing"

	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/reactable"
)

// Use real team initialization and elemental applications. Manually enabling
// the reaction would hide differences between the two frame tables.
func fieldApply(c *core.Core, actor int, elem attributes.Element) {
	ai := info.AttackInfo{ActorIndex: actor, Abil: "Elemental hit", AttackTag: attacks.AttackTagElementalArt, ICDTag: attacks.ICDTagNone, ICDGroup: attacks.ICDGroupDefault, Element: elem, Durability: 25, Mult: 1}
	c.QueueAttack(ai, combat.NewSingleTargetHit(c.Combat.PrimaryTarget().Key()), 0, 1)
	enhancedAdvance(c, 1)
}

func TestFieldVesnaOnlyConvertsCryoSwirl(t *testing.T) {
	c, _, v := enhancedCore(t, 0, nil, keys.Vesna, keys.Qiqi, keys.Razor)
	var count int
	c.Events.Subscribe(event.OnSuperconduct, func(...any) { count++ }, "vesna-check")
	fieldApply(c, 1, attributes.Cryo)
	fieldApply(c, 2, attributes.Electro)
	if count != 1 || v.StatusIsActive(reactable.PolestarFieldKey) {
		t.Fatal("Vesna alone must leave ordinary superconduct intact")
	}
}

func TestFieldVortexContributors(t *testing.T) {
	for _, key := range []keys.Char{keys.Vesna, keys.Sandrone, keys.Odette} {
		t.Run(key.String(), func(t *testing.T) {
			c, _, ch := enhancedCore(t, 0, nil, key, keys.Qiqi, keys.Sucrose, keys.Razor)
			var contributions [4]int
			c.Events.Subscribe(event.OnSpecialReactionAttack, func(args ...any) {
				ai := args[1].(*info.AttackEvent).Info
				if ai.AttackTag == attacks.AttackTagReactionStellarSwirl {
					contributions[ai.ActorIndex]++
				}
			}, "field-vortex")
			fieldApply(c, 1, attributes.Cryo)
			fieldApply(c, 2, attributes.Anemo)
			if !ch.StatusIsActive(reactable.RadianceSwirlKey) || contributions != [4]int{0, 1, 1, 0} {
				t.Fatalf("missing vortex or wrong contributors %v", contributions)
			}
			enhancedAdvance(c, 185)
			if contributions != [4]int{0, 2, 2, 0} || c.Flags.Custom[reactable.StellarSwirlStacksKey] != 0 {
				t.Fatalf("vortex failed to detonate once: %v", contributions)
			}
		})
	}
}

func TestFieldPrismExpiry(t *testing.T) {
	for _, key := range []keys.Char{keys.Sandrone, keys.Odette, keys.Danica} {
		t.Run(key.String(), func(t *testing.T) {
			c, e, ch := enhancedCore(t, 0, nil, key, keys.Qiqi, keys.Razor)
			fieldApply(c, 1, attributes.Cryo)
			fieldApply(c, 2, attributes.Electro)
			if !e.ResistModIsActive(reactable.StellarConductShredKey) || !ch.StatusIsActive(reactable.PolestarFieldKey) {
				t.Fatal("missing polestar field on first reaction")
			}
			enhancedAdvance(c, 10)
			fieldApply(c, 1, attributes.Cryo)
			fieldApply(c, 1, attributes.Cryo)
			enhancedAdvance(c, 234)
			stacks := ch.Tags[reactable.PolestarFieldStacksKey]
			if stacks < 1 || stacks > 2 {
				t.Fatalf("unexpected first settlement: %d", stacks)
			}
			enhancedAdvance(c, 120)
			if ch.StatusIsActive(reactable.PolestarFieldKey) || e.ResistModIsActive(reactable.StellarConductShredKey) {
				t.Error("prism disappeared but its proximity effects are still active")
			}
			if ch.Tags[reactable.PolestarFieldStacksKey] != stacks {
				t.Error("the released coefficient must survive field exit for the rest of its four seconds")
			}
			enhancedAdvance(c, 120)
			if ch.Tags[reactable.PolestarFieldStacksKey] != 0 {
				t.Fatal("the released coefficient survived its four-second timer")
			}
		})
	}
}

func TestFieldReactionBonuses(t *testing.T) {
	c, _, ch := enhancedCore(t, 0, nil, keys.Odette)
	_, _ = ch.Skill(nil)
	enhancedAdvance(c, 2)
	closeEnh(t, ch.ReactBonus(info.AttackInfo{AttackTag: attacks.AttackTagReactionStellarSwirl}), .60)
	c, e, _ := enhancedCore(t, 0, nil, keys.Anastasya)
	for _, tag := range []attacks.AttackTag{attacks.AttackTagDirectStellarSwirl, attacks.AttackTagReactionStarDiffusionCryo} {
		a := &info.AttackEvent{Info: info.AttackInfo{ActorIndex: 0, AttackTag: tag, Mult: 2}}
		c.Events.Emit(event.OnEnemyHit, e, a)
		closeEnh(t, a.Info.Mult, 2.2)
	}
}

func TestFieldRecordedCryoSwirlWithQiqi(t *testing.T) {
	for _, key := range []keys.Char{keys.Sandrone, keys.Odette} {
		t.Run(key.String(), func(t *testing.T) {
			c, _, healer := enhancedCore(t, 6, nil, keys.Qiqi, key, keys.Sucrose)
			_, _ = healer.Skill(nil)
			enhancedAdvance(c, 40)
			fieldApply(c, 0, attributes.Cryo)
			fieldApply(c, 2, attributes.Anemo)
			_, _ = healer.Burst(nil)
			enhancedAdvance(c, 85)
			c.Player.SetActive(1)
			c.Events.Emit(event.OnCharacterSwap, 0, 1)
			ch := c.Player.ByIndex(1)
			standard := info.AttackInfo{AttackTag: attacks.AttackTagDirectStellarSwirl}
			closeEnh(t, ch.ReactBonus(standard), .5)
			var hits int
			c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
				ai := args[1].(*info.AttackEvent).Info
				if ai.ActorIndex != 1 || !ai.IsDirectStarDamage() {
					return
				}
				hits++
				if ai.Element != attributes.Cryo {
					t.Fatal("element must stay Cryo")
				}
				closeEnh(t, ch.ReactBonus(ai), ch.ReactBonus(standard))
				closeEnh(t, ai.FlatDmg, 6*healer.TotalAtk())
			}, "field-cryoswirl")
			_, _ = ch.Skill(nil)
			if key == keys.Odette {
				enhancedAdvance(c, 46)
				_, _ = ch.Skill(nil)
			}
			enhancedAdvance(c, 80)
			if hits != 1 {
				t.Fatalf("expected one direct stellar hit, got %d", hits)
			}
		})
	}
}
