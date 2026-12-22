package characters

import (
	"testing"

	_ "github.com/genshinsim/gcsim/internal/characters/danica"
	_ "github.com/genshinsim/gcsim/internal/characters/iansan"
	_ "github.com/genshinsim/gcsim/internal/characters/ifa"
	_ "github.com/genshinsim/gcsim/internal/characters/kachina"
	"github.com/genshinsim/gcsim/internal/template/dendrocore"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/construct"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/core/player/shield"
)

func TestDanicaOffFieldResolveAndGuard(t *testing.T) {
	c, e, ch := enhancedCore(t, 0, nil, keys.Danica, keys.Diona)
	if _, err := ch.Skill(nil); err != nil {
		t.Fatal(err)
	}
	c.Player.SetActive(1)
	hit := &info.AttackEvent{Info: info.AttackInfo{ActorIndex: 1, Element: attributes.Cryo}}
	c.Events.Emit(event.OnEnemyDamage, e, hit, 1., false)
	c.Events.Emit(event.OnEnemyDamage, e, hit, 1., false)
	c.Player.SetActive(0)
	c.Events.Emit(event.OnCharacterSwap, 1, 0)
	if c.Player.Shields.Get(shield.DanicaGuard) != nil {
		t.Fatal("two simultaneous hits filled resolve")
	}
	enhancedAdvance(c, 6)
	c.Player.SetActive(1)
	c.Events.Emit(event.OnEnemyDamage, e, hit, 1., false)
	c.Player.SetActive(0)
	c.Events.Emit(event.OnCharacterSwap, 1, 0)
	s := c.Player.Shields.Get(shield.DanicaGuard)
	if s == nil || s.CurrentHP() <= 0 {
		t.Fatal("full resolve failed to shield on swap")
	}
}
func TestDanicaCleanerBurstResolve(t *testing.T) {
	for _, tc := range []struct {
		name             string
		burstAfterEntry  bool
		fieldBeforeEntry bool
		fieldAfterEntry  bool
		entryFrame       int
		wantRefill       bool
	}{
		{"burst during Cleaner", true, true, false, 180, true},
		{"enter Cleaner before expiry", false, true, false, 1199, true},
		{"enter Cleaner at expiry", false, true, false, 1200, false},
		{"enter without Radiance", false, false, false, 180, false},
		{"gain Radiance during Cleaner", false, false, true, 180, true},
	} {
		t.Run(tc.name, func(t *testing.T) {
			c, _, ch := enhancedCore(t, 0, nil, keys.Danica)
			setTestField(c, tc.fieldBeforeEntry)
			if !tc.burstAfterEntry {
				if _, err := ch.Burst(nil); err != nil {
					t.Fatal(err)
				}
			}
			enhancedAdvance(c, tc.entryFrame-180)
			if _, err := ch.Skill(nil); err != nil {
				t.Fatal(err)
			}
			for range 4 {
				if _, err := ch.Attack(nil); err != nil {
					t.Fatal(err)
				}
				enhancedAdvance(c, 45)
			}
			if ready, _ := ch.ActionReady(action.ActionSkill, nil); !ready {
				t.Fatal("four anchor normals did not unlock the first sweep")
			}
			if _, err := ch.Skill(nil); err != nil {
				t.Fatal(err)
			}
			if tc.burstAfterEntry {
				if _, err := ch.Burst(nil); err != nil {
					t.Fatal(err)
				}
			}
			if tc.fieldAfterEntry {
				setTestField(c, true)
				enhancedAdvance(c, 1)
			}
			if ready, _ := ch.ActionReady(action.ActionSkill, nil); ready != tc.wantRefill {
				t.Fatalf("second sweep ready = %t, want %t", ready, tc.wantRefill)
			}
			if tc.wantRefill {
				if _, err := ch.Skill(nil); err != nil {
					t.Fatal(err)
				}
				enhancedAdvance(c, 1)
				if ready, _ := ch.ActionReady(action.ActionSkill, nil); ready {
					t.Fatal("same burst and form granted a third sweep")
				}
			}
		})
	}
}

func TestKachinaMountedSlamAndDismount(t *testing.T) {
	c, _, ch := enhancedCore(t, 2, nil, keys.Kachina, keys.Diona)
	count := 0
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		if args[1].(*info.AttackEvent).Info.Abil == "Turbo Twirly" {
			count++
		}
	}, "test-slam")
	if _, err := ch.Skill(map[string]int{"mount": 1}); err != nil {
		t.Fatal(err)
	}
	enhancedAdvance(c, 160)
	if count != 0 {
		t.Fatal("mounted drill attacked without input")
	}
	if c.Constructs.CountByType(construct.GeoConstructKachinaSkill) != 1 {
		t.Fatal("drill missing from construct list")
	}
	if _, err := ch.Attack(nil); err != nil {
		t.Fatal(err)
	}
	enhancedAdvance(c, 32)
	points, _ := ch.Condition([]string{"nightsoul", "points"})
	if points != 50. || count != 1 {
		t.Fatalf("mounted slam: points=%v hits=%d", points, count)
	}
	if ok, _ := ch.ActionReady(action.ActionSkill, nil); !ok {
		t.Fatal("dismount blocked by summon cooldown")
	}
	if _, err := ch.Skill(nil); err != nil {
		t.Fatal(err)
	}
	enhancedAdvance(c, 120)
	if count != 2 {
		t.Fatal("independent slam missing")
	}
	if _, err := ch.Burst(nil); err != nil {
		t.Fatal(err)
	}
	points, _ = ch.Condition([]string{"nightsoul", "points"})
	if points != 60. {
		t.Fatalf("C2 points %v", points)
	}
}
func TestNeferConvertsExistingCoreOnlyAtAscendantGleam(t *testing.T) {
	for _, team := range [][]keys.Char{{keys.Nefer}, {keys.Nefer, keys.Illuga}} {
		c, e, ch := enhancedCore(t, 0, nil, team...)
		g := dendrocore.New(c, e.Shape(), &info.AttackEvent{Info: info.AttackInfo{ActorIndex: 0}})
		c.Combat.AddGadget(g)
		if _, err := ch.Skill(nil); err != nil {
			t.Fatal(err)
		}
		want := info.GadgetTypDendroCore
		if len(team) == 2 {
			want = info.GadgetTypSeedOfDeceit
		}
		if got := c.Combat.Gadget(0).GadgetTyp(); got != want {
			t.Fatalf("team %v: gadget=%v want %v", team, got, want)
		}
		if len(team) == 2 {
			c.Combat.Gadget(0).HandleAttack(&info.AttackEvent{Info: info.AttackInfo{ActorIndex: 0, AttackTag: attacks.AttackTagNormal, Element: attributes.Electro, Durability: 25}})
			if c.Combat.GadgetCount() != 1 {
				t.Fatal("converted seed reacted to Electro")
			}
			if _, err := ch.ChargeAttack(nil); err != nil {
				t.Fatal(err)
			}
			if c.Combat.GadgetCount() != 0 {
				t.Fatal("charged attack did not absorb nearby seed")
			}
		}
	}
}
func TestIfaFlightJumpAndIllugaPyroCrystallize(t *testing.T) {
	c, _, ch := enhancedCore(t, 0, nil, keys.Ifa)
	if _, err := ch.Skill(nil); err != nil {
		t.Fatal(err)
	}
	if _, err := ch.Jump(map[string]int{"nightsoul_cost": 5}); err != nil {
		t.Fatal(err)
	}
	points, _ := ch.Condition([]string{"nightsoul", "points"})
	if points != 75. {
		t.Fatalf("flight jump points %v", points)
	}
	c, e, ch := enhancedCore(t, 1, nil, keys.Illuga)
	ch.Energy = 0
	c.Events.Emit(event.OnCrystallizePyro, e, &info.AttackEvent{Info: info.AttackInfo{ActorIndex: 0}})
	if ch.Energy != 12 {
		t.Fatalf("C1 fire shard energy %v", ch.Energy)
	}
}

// Run the same burst with and without an explicit movement input from a teammate.
func TestIansanMovementInputRestoresNightsoul(t *testing.T) {
	remaining := func(dist float64) float64 {
		c, _, ch := enhancedCore(t, 0, nil, keys.Iansan, keys.Diona)
		if _, err := ch.Burst(nil); err != nil {
			t.Fatal(err)
		}
		enhancedAdvance(c, 42)
		c.Player.SetActive(1)
		c.Events.Emit(event.OnMovement, dist)
		enhancedAdvance(c, 18)
		amount, err := ch.Condition([]string{"nightsoul", "points"})
		if err != nil {
			t.Fatal(err)
		}
		return amount.(float64)
	}
	if d := remaining(10) - remaining(0); d < 6.69 || d > 6.71 {
		t.Fatalf("moving 10m restored %.3f additional points", d)
	}
}
