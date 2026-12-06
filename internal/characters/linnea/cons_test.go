package linnea

import (
	"math"
	"testing"

	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/combat"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/reactable"
)

func TestFieldCatalogSharesOneStackAcrossMoondriftContributors(t *testing.T) {
	c, ch, _ := setupTiming(t, 1)
	ch.c1OnSkill()
	// Spending five of the six stacks leaves exactly one for the first projectile.
	ch.consumeCatalogForMillion()
	added := 0.75 * ch.TotalDef(false)
	if added <= 0 {
		t.Fatal("test needs positive DEF")
	}
	var contributions, hits int
	c.Events.Subscribe(event.OnSpecialReactionAttack, func(args ...any) {
		ae := args[1].(*info.AttackEvent)
		want := 0.0
		if contributions < 2 {
			want = added
		}
		if ae.Info.FlatDmg != want {
			t.Errorf("contribution %d: bonus = %v, want %v", contributions, ae.Info.FlatDmg, want)
		}
		contributions++
	}, "test-catalog-contributors")
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		if args[1].(*info.AttackEvent).Info.AttackTag == attacks.AttackTagReactionLunarCrystallize {
			hits++
		}
	}, "test-moondrift-hits")
	target := c.Combat.PrimaryTarget()
	reactable.DoLCrAttackWithContrib([info.MaxChars]bool{}, target, c, 1)
	reactable.DoLCrAttackWithContrib([info.MaxChars]bool{true, true}, target, c, 1)
	tickTo(c, 60)
	if contributions != 6 || hits != 3 || ch.fieldCatalogStacks != 0 {
		t.Fatalf("contributions=%d, hits=%d, stacks=%d; want 6, 3, 0", contributions, hits, ch.fieldCatalogStacks)
	}
}

func TestFieldCatalogDamagePosition(t *testing.T) {
	for _, direct := range []bool{false, true} {
		damage := func(cons int) (float64, float64) {
			c, ch, _ := setupTiming(t, cons)
			ch.c1OnSkill()
			target := c.Combat.PrimaryTarget()
			tag := attacks.AttackTagReactionLunarCrystallize
			if direct {
				tag = attacks.AttackTagDirectLunarCrystallize
			}
			var hits int
			var firstDamage float64
			c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
				if args[1].(*info.AttackEvent).Info.AttackTag == tag {
					if hits == 0 {
						firstDamage = args[2].(float64)
					}
					hits++
				}
			}, "test-catalog-damage")
			setStats := func(ae *info.AttackEvent) {
				ae.Snapshot.Stats[attributes.EM] = 1000
				ae.Snapshot.Stats[attributes.CR] = 1
				ae.Snapshot.Stats[attributes.CD] = 0.5
				ae.Info.BaseDmgBonus += 0.2
				ae.Info.Elevation += 0.25
			}
			if direct {
				c.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
					setStats(args[1].(*info.AttackEvent))
				}, "test-direct-stats")
				c.QueueAttack(info.AttackInfo{ActorIndex: 0, AttackTag: tag, Element: attributes.Geo, UseDef: true, Mult: 1},
					combat.NewSingleTargetHit(target.Key()), 0, 1)
			} else {
				c.Events.Subscribe(event.OnSpecialReactionAttack, func(args ...any) {
					setStats(args[1].(*info.AttackEvent))
				}, "test-contributor-stats")
				reactable.DoLCrAttackWithContrib([info.MaxChars]bool{true, true}, target, c, 1)
			}
			tickTo(c, 60)
			if firstDamage <= 0 {
				t.Fatalf("direct=%t, C%d: damage=%v after %d hits", direct, cons, firstDamage, hits)
			}
			return firstDamage, ch.TotalDef(false)
		}
		base, _ := damage(0)
		buff, def := damage(1)
		// Crit and elevation apply. EM, base bonus and the 1.6 coefficient do not.
		want := 0.75 * def * 1.5 * 1.25
		if !direct {
			want *= 0.6 + 0.3 // the two contributors have identical crit and elevation
		}
		if math.Abs(buff-base-want) > 1e-6 {
			t.Errorf("direct=%t: buffed minus baseline = %v, want %v", direct, buff-base, want)
		}
	}
}
