package simulation_test

import (
	"fmt"
	"strings"
	"testing"

	"github.com/genshinsim/gcsim/internal/artifacts/empyreansojourn"
	"github.com/genshinsim/gcsim/internal/artifacts/epochaladvent"
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/enemy"
	"github.com/genshinsim/gcsim/pkg/gcs/ast"
	"github.com/genshinsim/gcsim/pkg/gcs/eval"
	"github.com/genshinsim/gcsim/pkg/gcs/parser"
	"github.com/genshinsim/gcsim/pkg/shortcut"
	"github.com/genshinsim/gcsim/pkg/simulation"
)

// Exercise the parser, equipment setup, action execution, cooldowns and multi-target hit callbacks.
func TestPreview7254Rotations(t *testing.T) {
	for _, tc := range []struct {
		name, weapon, set, rotation, hit string
		cons                             int
	}{
		{"danica", "torrentsofspring", "empyreansojourn", "skill[particles=3,particle_delay=1], attack:4, skill, burst", "Sweeper's Resolve", 0},
		{"danica", "blazinglionfang", "empyreansojourn", "skill, charge, attack, burst", "Guardian's Resolve", 2},
		{"anastasya", "silverdawn", "epochaladvent", "skill[particles=3,particle_delay=1], burst", "Polestar Judgment", 0},
		{"mitya", "starsealededict", "epochaladvent", "skill[particles=3,particle_delay=1], skill", "Variable Detection", 0},
		{"valeriy", "dullblade", "empyreansojourn", "skill[particle_delay=1], charge", "Point-Blank Mortar", 0},
		{"valeriy", "dullblade", "empyreansojourn", "skill[particles=3,particle_delay=1], attack", "Point-Blank Mortar", 6},
	} {
		t.Run(tc.name+tc.weapon, func(t *testing.T) {
			input := fmt.Sprintf("options duration=10;\ntarget lvl=90 resist=.1 pos=0,1;\ntarget lvl=90 resist=.1 pos=1,0;\n%s char lvl=90/90 cons=%d talent=10,10,10;\n%s add weapon=%q refine=5 lvl=90/90;\n%s add set=%q count=4;\nactive %s;\n%s %s;\n", tc.name, tc.cons, tc.name, tc.weapon, tc.name, tc.set, tc.name, tc.name, tc.rotation)
			file := ast.NewFile()
			cfg, program, err := parser.New(file, input).Parse()
			if err != nil || len(cfg.Errors) > 0 {
				t.Fatalf("parse failed: %v %v", err, cfg.Errors)
			}
			c, err := core.New(core.Opt{Seed: 1})
			if err != nil {
				t.Fatal(err)
			}
			evaluator, err := eval.NewEvaluator(file, program, c)
			if err != nil {
				t.Fatal(err)
			}
			sim, err := simulation.New(cfg, evaluator, c)
			if err != nil {
				t.Fatal(err)
			}
			hits, particles := 0, 0.
			c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
				if args[1].(*info.AttackEvent).Info.Abil == tc.hit {
					hits++
				}
			}, "test")
			c.Events.Subscribe(event.OnParticleReceived, func(args ...any) {
				p := args[0].(character.Particle)
				if p.Source == tc.name {
					particles += p.Num
				}
			}, "test")
			if _, err = sim.Run(); err != nil {
				t.Fatal(err)
			}
			if hits == 0 {
				t.Fatalf("rotation never hit with %s", tc.hit)
			}
			if (tc.name == "valeriy" || strings.Contains(tc.rotation, "particles=")) && particles != 3 {
				t.Fatalf("received %v particles across two targets; want 3", particles)
			}
		})
	}
}

func TestSilverdawnExtensionAndEnergyCooldown(t *testing.T) {
	c, h, _ := latestWeaponCore(t, keys.Silverdawn, 5)
	base := h.Stat(attributes.ATKP)
	c.Events.Emit(event.OnSkill)
	weaponNear(t, h.Stat(attributes.ATKP)-base, .88)
	hit := &info.AttackEvent{Info: info.AttackInfo{ActorIndex: h.Index(), AttackTag: attacks.AttackTagDirectStellarConduct}}
	c.Player.SetActive(1)
	for i := 0; i < 12; i++ {
		c.F = i * 6
		c.Events.Emit(event.OnEnemyDamage, nil, hit, 1., false)
		c.Events.Emit(event.OnStellarConduct, nil, hit)
	}
	weaponNear(t, h.Energy, 12)
	c.F = 1080
	c.Events.Emit(event.OnStellarConduct, nil, hit)
	weaponNear(t, h.Energy, 24)
	c.F = 1799
	weaponNear(t, h.Stat(attributes.ATKP)-base, .88)
	c.F++
	weaponNear(t, h.Stat(attributes.ATKP), base)
}
func TestTorrentsOfSpringOffFieldAndExpiry(t *testing.T) {
	c, h, ally := latestWeaponCore(t, keys.TorrentsOfSpring, 1)
	base := h.Stat(attributes.ATKP)
	c.Player.SetActive(1)
	ai := info.AttackInfo{ActorIndex: 0, Element: attributes.Electro, AttackTag: attacks.AttackTagNormal}
	stellar := info.AttackInfo{AttackTag: attacks.AttackTagDirectStellarConduct}
	atk := &info.AttackEvent{Info: ai}
	c.Events.Emit(event.OnEnemyHit, nil, atk)
	weaponNear(t, ally.ReactBonus(stellar), .2)
	weaponNear(t, h.ReactBonus(stellar), 0)
	c.Events.Emit(event.OnStellarConduct, nil, atk)
	weaponNear(t, ally.ReactBonus(stellar), .4)
	weaponNear(t, h.Stat(attributes.ATKP)-base, .16)
	c.F += 900
	weaponNear(t, ally.ReactBonus(stellar), 0)
	weaponNear(t, h.Stat(attributes.ATKP), base)
}

func TestPreviewSetsAndAliases(t *testing.T) {
	for name, key := range map[string]keys.Weapon{"秘星典谕": keys.StarsealedEdict, "chernaya": keys.StarsealedEdict, "炎烈狮牙": keys.BlazingLionfang, "春潮": keys.TorrentsOfSpring, "银昼": keys.Silverdawn} {
		if shortcut.WeaponNameToKey[name] != key {
			t.Fatalf("missing %s", name)
		}
	}
	if shortcut.CharNameToKey["达妮卡"] != keys.Danica || shortcut.SetNameToKey["肇史之遗"] != keys.EpochalAdvent || shortcut.SetNameToKey["遥天奉翠华引"] != keys.EmpyreanSojourn {
		t.Fatal("missing CN content aliases")
	}
	c, h, _ := latestWeaponCore(t, keys.Silverdawn, 1)
	initialATK, initialER := h.Stat(attributes.ATKP), h.Stat(attributes.ER)
	_, err := epochaladvent.NewSet(c, h, 4, nil)
	if err != nil {
		t.Fatal(err)
	}
	_, err = empyreansojourn.NewSet(c, h, 4, nil)
	if err != nil {
		t.Fatal(err)
	}
	weaponNear(t, h.Stat(attributes.ATKP)-initialATK, .18)
	weaponNear(t, h.Stat(attributes.ER)-initialER, .20)
	check := func(ele attributes.Element, tag attacks.AttackTag, cr, dmg float64) {
		t.Helper()
		a := &info.AttackEvent{Info: info.AttackInfo{ActorIndex: h.Index(), Element: ele, AttackTag: tag}}
		h.ApplyAttackMods(a, nil)
		weaponNear(t, a.Snapshot.Stats[attributes.CR], cr)
		weaponNear(t, a.Snapshot.Stats[attributes.DmgP], dmg)
	}
	c.Events.Emit(event.OnAttack)
	c.Events.Emit(event.OnAttack)
	c.Events.Emit(event.OnAttack)
	check(attributes.Electro, attacks.AttackTagElementalArt, 0, .25)
	check(attributes.Cryo, attacks.AttackTagNormal, .20, 0)
	check(attributes.Cryo, attacks.AttackTagDirectStellarConduct, .40, 0)
	advance := func(n int) {
		for range n {
			c.F++
			if err := c.Tick(); err != nil {
				t.Fatal(err)
			}
		}
	}
	advance(179)
	check(attributes.Cryo, attacks.AttackTagElementalBurst, .20, .25)
	advance(1)
	c.Player.SetActive(1)
	c.Events.Emit(event.OnCharacterSwap, 0, 1)
	advance(250)
	check(attributes.Cryo, attacks.AttackTagNormal, .20, 0)
	c.Player.SetActive(0)
	c.Events.Emit(event.OnCharacterSwap, 1, 0)
	advance(179)
	check(attributes.Cryo, attacks.AttackTagNormal, .20, 0)
	advance(1)
	check(attributes.Cryo, attacks.AttackTagNormal, 0, 0)
}

func TestBlazingLionfangBenchAndSwap(t *testing.T) {
	c, h, _ := latestWeaponCore(t, keys.BlazingLionfang, 5)
	target := enemy.New(c, info.EnemyProfile{Level: 90, Pos: info.Coord{Y: 1, R: 1}})
	c.Combat.AddEnemy(target)
	base := h.Stat(attributes.ATKP)
	hits := 0
	c.Events.Subscribe(event.OnApplyAttack, func(args ...any) {
		a := args[0].(*info.AttackEvent)
		if a.Info.Abil == "Blazing Lionfang" {
			hits++
			weaponNear(t, a.Info.Mult, 5.6)
		}
	}, "test")
	swap := func(from, to int) { c.Player.SetActive(to); c.Events.Emit(event.OnCharacterSwap, from, to) }
	swap(0, 1)
	c.F = 299
	weaponNear(t, h.Stat(attributes.ATKP), base)
	c.F = 300
	weaponNear(t, h.Stat(attributes.ATKP)-base, .40)
	swap(1, 0)
	if hits != 1 {
		t.Fatalf("expected swap hit, got %d", hits)
	}
	c.F = 340
	swap(0, 1)
	c.F = 640
	swap(1, 0)
	if hits != 1 {
		t.Fatal("ignored 14s ICD")
	}
	c.F = 1239
	weaponNear(t, h.Stat(attributes.ATKP)-base, .40)
	c.F++
	weaponNear(t, h.Stat(attributes.ATKP), base)
}
