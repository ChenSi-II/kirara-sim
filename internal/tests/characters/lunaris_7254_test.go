package characters

import (
	"fmt"
	"slices"
	"testing"

	_ "github.com/genshinsim/gcsim/internal/characters/anastasya"
	_ "github.com/genshinsim/gcsim/internal/characters/mitya"
	_ "github.com/genshinsim/gcsim/internal/characters/valeriy"
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/enemy"
)

type gaugeTrace struct {
	hits    []info.Durability
	stellar []int
	applied []int
}

// OnEnemyHit sees the original gauge. OnElementApplied sees only successful
// applications, before the reaction can consume any of their gauge.
func traceGauge(t *testing.T, c *core.Core, target info.Target, ele attributes.Element) *gaugeTrace {
	t.Helper()
	g := &gaugeTrace{}
	id := fmt.Sprintf("gauge-%d", target.Key())
	c.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
		a := args[1].(*info.AttackEvent).Info
		if args[0] != target || a.ActorIndex != 0 {
			return
		}
		if a.AttackTag.IsStellar() {
			if a.Durability != 0 {
				t.Errorf("%s carried %v gauge", a.Abil, a.Durability)
			}
			g.stellar = append(g.stellar, c.F)
			return
		}
		g.hits = append(g.hits, a.Durability)
	}, id)
	c.Events.Subscribe(event.OnElementApplied, func(args ...any) {
		a := args[1].(*info.AttackEvent).Info
		if args[0] != target || a.ActorIndex != 0 {
			return
		}
		if a.Element != ele || a.AttackTag.IsStellar() || len(g.hits) == 0 || a.Durability != g.hits[len(g.hits)-1] {
			t.Errorf("unexpected application at %d: %s, %v, %v", c.F, a.Abil, a.Element, a.Durability)
		}
		g.applied = append(g.applied, c.F)
	}, id)
	return g
}

func TestLunarisICDReset(t *testing.T) {
	for _, tc := range []struct {
		group  attacks.ICDGroup
		frames int
	}{
		{attacks.ICDGroupAnastasyaCrown, 96},
		{attacks.ICDGroupAnastasyaGlory, 150},
		{attacks.ICDGroupValeriyBurst, 120},
		{attacks.ICDGroupIfaSkillHit, 720},
		{attacks.ICDGroupIfaSedationMark, 120},
	} {
		c, e, _ := enhancedCore(t, 0, nil, keys.Ifa)
		apply := func() float64 { return e.WillApplyEle(attacks.ICDTagNormalAttack, tc.group, 0) }
		if apply() != 1 {
			t.Fatalf("group %d did not apply on its first hit", tc.group)
		}
		enhancedAdvance(c, tc.frames)
		if apply() != 1 {
			t.Fatalf("group %d failed to reset within %d frames", tc.group, tc.frames)
		}
		enhancedAdvance(c, tc.frames-2)
		if apply() != 0 {
			t.Fatalf("group %d reset too early", tc.group)
		}
	}
}

func (g *gaugeTrace) check(t *testing.T, hits []info.Durability, stellar, applied []int) {
	t.Helper()
	if !slices.Equal(g.hits, hits) || !slices.Equal(g.stellar, stellar) || !slices.Equal(g.applied, applied) {
		t.Fatalf("hit gauges %v, stellar frames %v, application frames %v; want %v, %v, %v",
			g.hits, g.stellar, g.applied, hits, stellar, applied)
	}
}

func TestLunarisDanicaBurst(t *testing.T) {
	c, e, ch := enhancedCore(t, 0, nil, keys.Danica)
	setTestField(c, true)
	g := traceGauge(t, c, e, attributes.Electro)
	late := enemy.New(c, info.EnemyProfile{Level: 90, Pos: info.Coord{X: 12, R: 1}})
	c.Combat.AddEnemy(late)
	other := traceGauge(t, c, late, attributes.Electro)
	if _, err := ch.Burst(nil); err != nil {
		t.Fatal(err)
	}
	enhancedAdvance(c, 35)
	late.SetPos(info.Point{X: 1})
	enhancedAdvance(c, 55)
	g.check(t, []info.Durability{25, 0, 25, 0, 25}, []int{30, 70}, []int{30, 50, 70})
	other.check(t, []info.Durability{0, 25, 0, 25}, []int{70}, []int{50, 70})
}

func TestLunarisAnastasyaCrown(t *testing.T) {
	for _, radiance := range []bool{false, true} {
		t.Run(fmt.Sprintf("radiance=%t", radiance), func(t *testing.T) {
			c, e, ch := enhancedCore(t, 0, nil, keys.Anastasya)
			setTestField(c, radiance)
			g := traceGauge(t, c, e, attributes.Cryo)
			if _, err := ch.Skill(nil); err != nil {
				t.Fatal(err)
			}
			enhancedAdvance(c, 60)
			if _, err := ch.Burst(nil); err != nil {
				t.Fatal(err)
			}
			enhancedAdvance(c, 200)
			if radiance {
				g.check(t, []info.Durability{25, 25, 25, 25}, []int{126, 132, 246, 252}, []int{24, 105, 120, 240})
			} else {
				g.check(t, []info.Durability{25, 25, 25, 25, 25, 25}, []int{132, 252}, []int{24, 105, 120, 240})
			}
		})
	}
}

func TestLunarisAnastasyaGlory(t *testing.T) {
	for _, radiance := range []bool{false, true} {
		t.Run(fmt.Sprintf("radiance=%t", radiance), func(t *testing.T) {
			c, e, ch := enhancedCore(t, 0, nil, keys.Anastasya)
			setTestField(c, radiance)
			g := traceGauge(t, c, e, attributes.Cryo)
			if _, err := ch.Skill(map[string]int{"hold": 1}); err != nil {
				t.Fatal(err)
			}
			enhancedAdvance(c, 60)
			for range 5 {
				if _, err := ch.Attack(nil); err != nil {
					t.Fatal(err)
				}
				enhancedAdvance(c, 42)
			}
			if radiance {
				g.check(t, []info.Durability{25, 25, 25, 25, 25, 25}, []int{78, 126, 162, 216, 258}, []int{24, 120, 210, 252})
			} else {
				// The timer started at frame 78 and expired before the fifth input's first hit.
				g.check(t, []info.Durability{25, 25, 25, 25, 25, 25, 25, 25, 25, 25, 25}, nil, []int{24, 78, 126, 204, 216, 246, 258})
			}
		})
	}
}

func TestLunarisValeriyShrapnel(t *testing.T) {
	c, e, ch := enhancedCore(t, 0, nil, keys.Valeriy)
	g := traceGauge(t, c, e, attributes.Electro)
	late := enemy.New(c, info.EnemyProfile{Level: 90, Pos: info.Coord{X: 12, R: 1}})
	c.Combat.AddEnemy(late)
	other := traceGauge(t, c, late, attributes.Electro)
	if _, err := ch.Burst(nil); err != nil {
		t.Fatal(err)
	}
	enhancedAdvance(c, 90)
	late.SetPos(info.Point{X: 1})
	enhancedAdvance(c, 220)
	g.check(t, []info.Durability{25, 25, 25, 25, 25, 25}, nil, []int{45, 60, 180, 300})
	other.check(t, []info.Durability{25, 25, 25, 25}, nil, []int{120, 240})
}

func TestLunarisMityaCoreAndBurst(t *testing.T) {
	c, e, ch := enhancedCore(t, 0, nil, keys.Mitya)
	g := traceGauge(t, c, e, attributes.Electro)
	if _, err := ch.Skill(nil); err != nil {
		t.Fatal(err)
	}
	enhancedAdvance(c, 50)
	if _, err := ch.Burst(nil); err != nil {
		t.Fatal(err)
	}
	enhancedAdvance(c, 320)
	g.check(t, []info.Durability{25, 50, 25, 25, 25}, nil, []int{24, 95, 120, 360})
}

func TestLunarisKachinaGeo(t *testing.T) {
	c, e, ch := enhancedCore(t, 6, nil, keys.Kachina)
	g := traceGauge(t, c, e, attributes.Geo)
	if _, err := ch.Skill(nil); err != nil {
		t.Fatal(err)
	}
	enhancedAdvance(c, 60)
	if _, err := ch.Burst(nil); err != nil {
		t.Fatal(err)
	}
	enhancedAdvance(c, 45)
	c.Events.Emit(event.OnShieldBreak)
	c.Events.Emit(event.OnShieldBreak)
	g.check(t, []info.Durability{25, 25, 25}, nil, []int{30, 102, 105})
}

func TestLunarisKachinaInfusedCharge(t *testing.T) {
	c, e, ch := enhancedCore(t, 0, nil, keys.Kachina)
	c.Player.AddWeaponInfuse(0, "test", attributes.Cryo, 150, true, attacks.AttackTagNormal, attacks.AttackTagExtra)
	g := traceGauge(t, c, e, attributes.Cryo)
	if _, err := ch.Attack(nil); err != nil {
		t.Fatal(err)
	}
	enhancedAdvance(c, 42)
	if _, err := ch.ChargeAttack(nil); err != nil {
		t.Fatal(err)
	}
	enhancedAdvance(c, 52)
	g.check(t, []info.Durability{25, 25}, nil, []int{18, 72})
}

func TestLunarisIfaTonicShot(t *testing.T) {
	c, e, ch := enhancedCore(t, 0, nil, keys.Ifa)
	g := traceGauge(t, c, e, attributes.Anemo)
	if _, err := ch.Skill(nil); err != nil {
		t.Fatal(err)
	}
	enhancedAdvance(c, 32)
	for range 4 {
		if _, err := ch.Attack(nil); err != nil {
			t.Fatal(err)
		}
		enhancedAdvance(c, 54)
	}
	g.check(t, []info.Durability{25, 25, 25, 25}, nil, []int{35, 143})
}

func TestLunarisIfaOverlappingMarks(t *testing.T) {
	c, e, ch := enhancedCore(t, 0, nil, keys.Ifa)
	other := enemy.New(c, info.EnemyProfile{Level: 90, Pos: info.Coord{X: 1, R: 1}})
	c.Combat.AddEnemy(other)
	for _, target := range []*enemy.Enemy{e, other} {
		target.SetAuraDurability(info.ReactionModKeyPyro, 50, 0)
	}
	hits, applied := 0, 0
	c.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
		if args[0] == e && args[1].(*info.AttackEvent).Info.Abil == "Sedation Mark" {
			hits++
		}
	}, "mark-hits")
	c.Events.Subscribe(event.OnElementApplied, func(args ...any) {
		a := args[1].(*info.AttackEvent).Info
		if args[0] == e && a.Abil == "Sedation Mark" {
			if a.Element != attributes.Pyro || a.Durability != 25 {
				t.Errorf("unexpected mark application: %v %v", a.Element, a.Durability)
			}
			applied++
		}
	}, "mark-application")
	if _, err := ch.Burst(nil); err != nil {
		t.Fatal(err)
	}
	enhancedAdvance(c, 90)
	if hits != 2 || applied != 1 {
		t.Fatalf("overlapping marks: got %d hits and %d applications, want 2 and 1", hits, applied)
	}
}

func TestLunarisPlunge(t *testing.T) {
	for _, key := range []keys.Char{keys.Mitya, keys.Danica, keys.Valeriy, keys.Kachina, keys.Anastasya, keys.Ifa} {
		t.Run(key.String(), func(t *testing.T) {
			c, e, ch := enhancedCore(t, 0, nil, key)
			ele := attributes.Physical
			var applied []int
			switch key {
			case keys.Mitya:
				ele, applied = attributes.Electro, []int{40}
			case keys.Ifa:
				ele, applied = attributes.Anemo, []int{40}
				// Enter and then exit Nightsoul to unlock a plunge.
				for range 2 {
					if _, err := ch.Skill(nil); err != nil {
						t.Fatal(err)
					}
				}
			}
			g := traceGauge(t, c, e, ele)
			if _, err := ch.HighPlungeAttack(map[string]int{"collision": 1}); err != nil {
				t.Fatal(err)
			}
			enhancedAdvance(c, 65)
			g.check(t, []info.Durability{0, 25}, nil, applied)
		})
	}
}

func TestLunarisInfusedPlunge(t *testing.T) {
	for _, key := range []keys.Char{keys.Danica, keys.Valeriy, keys.Kachina} {
		t.Run(key.String(), func(t *testing.T) {
			c, e, ch := enhancedCore(t, 0, nil, key)
			c.Player.AddWeaponInfuse(0, "test", attributes.Cryo, 90, true, attacks.AttackTagPlunge)
			g := traceGauge(t, c, e, attributes.Cryo)
			if _, err := ch.LowPlungeAttack(map[string]int{"collision": 1}); err != nil {
				t.Fatal(err)
			}
			enhancedAdvance(c, 65)
			g.check(t, []info.Durability{0, 25}, nil, []int{40})
		})
	}
}
