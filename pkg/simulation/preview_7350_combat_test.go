package simulation_test

import (
	"math/rand"
	"testing"

	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/core/player"
	"github.com/genshinsim/gcsim/pkg/enemy"
)

func TestPreview7350YanfeiExit(t *testing.T) {
	c := previewTeam(t, previewProfile(keys.Yanfei, 6), previewProfile(keys.Yelan, 0))
	y := c.Player.ActiveChar()
	y.BaseStats[attributes.CR] = 1
	pyro := y.Stat(attributes.PyroP)
	check := func(seals int, bonus float64) {
		t.Helper()
		n, err := y.Condition([]string{"seal-count"})
		if err != nil || n != seals {
			t.Fatalf("frame %d: got %v seals, want %d (%v)", c.F, n, seals, err)
		}
		a := info.AttackEvent{Info: info.AttackInfo{AttackTag: attacks.AttackTagExtra}}
		y.ApplyAttackMods(&a, c.Combat.PrimaryTarget())
		weaponNear(t, a.Snapshot.Stats[attributes.DmgP], bonus)
	}
	if _, err := y.Burst(nil); err != nil {
		t.Fatal(err)
	}
	advancePreview(t, c, 50)
	check(4, .622)
	c.Player.SetActive(1)
	c.Events.Emit(event.OnCharacterSwap, 0, 1)
	check(0, 0)
	advancePreview(t, c, 80)
	check(0, 0)
	c.Player.SetActive(0)
	c.Events.Emit(event.OnCharacterSwap, 1, 0)
	advancePreview(t, c, 60)
	check(0, 0)

	var charges, followups int
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		switch a.Info.Abil {
		case "Charge Attack":
			charges++
			weaponNear(t, a.Info.Mult, 1.599904*2.4)
			weaponNear(t, a.Snapshot.Stats[attributes.PyroP], pyro)
			want := 0.
			if charges == 1 {
				want += .20 // A previously earned bonus survives, the seals do not.
			}
			weaponNear(t, a.Snapshot.Stats[attributes.DmgP], want)
		case "Blazing Eye (A4)":
			followups++
			weaponNear(t, a.Info.Mult, .8*2.4)
			weaponNear(t, a.Snapshot.Stats[attributes.DmgP], 0)
		}
	}, "yanfei-exit-test")
	for range 2 {
		if _, err := y.ChargeAttack(nil); err != nil {
			t.Fatal(err)
		}
		advancePreview(t, c, 90)
	}
	if charges != 2 || followups != 2 {
		t.Fatalf("got %d charged attacks and %d follow-ups", charges, followups)
	}
}

// Use the same draw for crits and Breakthrough so crit roll ordering cannot
// change the result at either side of the 34% and 68% thresholds.
type previewRoll float64

func (previewRoll) Seed(int64)     {}
func (r previewRoll) Int63() int64 { return int64(float64(r) * (1 << 63)) }

func TestPreview7350YelanLifeline(t *testing.T) {
	for _, tt := range []struct {
		name         string
		marked, hits int
		roll         previewRoll
		barb         bool
	}{
		{"negative", -1, 0, .01, false},
		{"zero", 0, 0, .01, false},
		{"one-success", 1, 1, .339, true},
		{"one-fail", 1, 1, .34, false},
		{"two-success", 2, 2, .679, true},
		{"two-fail", 2, 2, .68, false},
		{"three", 3, 3, .999, true},
		{"limited-by-live-enemies", 8, 2, .7, false},
	} {
		t.Run(tt.name, func(t *testing.T) {
			p := previewProfile(keys.Yelan, 4)
			p.Params["breakthrough"] = 0
			c := previewTeam(t, p, previewProfile(keys.HuTao, 0))
			for _, x := range []float64{-2, 2} {
				c.Combat.AddEnemy(enemy.New(c, info.EnemyProfile{Level: 90, Pos: info.Coord{X: x, Y: 1, R: .5}}))
			}
			if tt.marked == 8 {
				c.Combat.KillEnemy(1)
			}
			y, ally := c.Player.ActiveChar(), c.Player.ByIndex(1)
			hp, em := ally.Stat(attributes.HPP), ally.Stat(attributes.EM)
			if _, err := y.Burst(nil); err != nil {
				t.Fatal(err)
			}
			advancePreview(t, c, 95)
			c.Rand = rand.New(tt.roll)
			casts := map[string]int{}
			particles, hits := 0, 0
			c.Events.Subscribe(event.OnApplyAttack, func(args ...any) {
				casts[args[0].(*info.AttackEvent).Info.Abil]++
			}, "lifeline-attacks")
			c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
				if args[1].(*info.AttackEvent).Info.Abil == "Lingering Lifeline" {
					hits++
				}
			}, "lifeline-hits")
			c.Events.Subscribe(event.OnParticleReceived, func(...any) { particles++ }, "lifeline-particles")
			if _, err := y.Skill(map[string]int{"marked": tt.marked}); err != nil {
				t.Fatal(err)
			}
			advancePreview(t, c, 140)
			waves := min(1, tt.hits)
			barbs := 0
			if tt.barb {
				barbs = 1
			}
			if hits != tt.hits || casts["Exquisite Throw"] != 3*waves || casts["Exquisite Throw (C2)"] != waves || casts["Exquisite Breakthrough Barb"] != barbs || particles != waves {
				t.Fatalf("got %d hits, %v and %d particle groups", hits, casts, particles)
			}
			weaponNear(t, ally.Stat(attributes.HPP)-hp, .15*float64(tt.hits))
			weaponNear(t, ally.Stat(attributes.EM)-em, 80*float64(waves))
			if tt.marked == 3 {
				// One C2 arrow hits the primary target, the 8% HP barb hits all
				// three. Each instance contributes 4% to the A4 bonus.
				for i, ch := range c.Player.Chars() {
					a := info.AttackEvent{Info: info.AttackInfo{ActorIndex: i, AttackTag: attacks.AttackTagNormal}}
					ch.ApplyAttackMods(&a, c.Combat.PrimaryTarget())
					want := .01 + 2*.035 + 4*.04
					if i == 1 {
						want *= .60
					}
					weaponNear(t, a.Snapshot.Stats[attributes.DmgP], want)
				}
				if _, err := y.Skill(map[string]int{"marked": 3}); err != nil {
					t.Fatal(err)
				}
				advancePreview(t, c, 40)
				weaponNear(t, ally.Stat(attributes.HPP)-hp, .60)
			}
		})
	}
}

func TestPreview7350PlungeRequiresAirborne(t *testing.T) {
	for _, k := range []keys.Char{keys.Pingmo, keys.Qingping} {
		t.Run(k.String(), func(t *testing.T) {
			c := previewTeam(t, previewProfile(k, 0))
			ch := c.Player.ActiveChar()
			casts := map[string]int{}
			c.Events.Subscribe(event.OnApplyAttack, func(args ...any) {
				casts[args[0].(*info.AttackEvent).Info.Abil]++
			}, "plunge")
			params := map[string]int{"collision": 1}
			if _, err := ch.Jump(nil); err != nil {
				t.Fatal(err)
			}
			if _, err := ch.LowPlungeAttack(params); err == nil {
				t.Fatal("ordinary jump allowed low plunge")
			}
			if _, err := ch.HighPlungeAttack(params); err == nil {
				t.Fatal("grounded character used high plunge")
			}
			advancePreview(t, c, 70)
			if len(casts) != 0 {
				t.Fatal("invalid plunge queued damage", casts)
			}
			ch.AddStatus(player.XianyunAirborneBuff, 60, false)
			if _, err := ch.Jump(nil); err != nil {
				t.Fatal(err)
			}
			if _, err := ch.HighPlungeAttack(params); err != nil {
				t.Fatal(err)
			}
			if _, err := ch.LowPlungeAttack(params); err == nil {
				t.Fatal("two plunges from one jump")
			}
			advancePreview(t, c, 70)
			c.Status.Add(player.StellarSwirlAirborneBuff, 60)
			if _, err := ch.Jump(nil); err != nil {
				t.Fatal(err)
			}
			if _, err := ch.LowPlungeAttack(nil); err != nil {
				t.Fatal(err)
			}
			advancePreview(t, c, 70)
			if c.Player.Airborne() != player.Grounded || casts["Plunge"] != 2 || casts["Plunge Collision"] != 1 {
				t.Fatalf("unexpected plunge sequence: %v", casts)
			}
		})
	}
}

func TestPreview7350GanyuShower(t *testing.T) {
	for _, tt := range []struct {
		name            string
		partner         keys.Char
		params          map[string]int
		interval, count int
	}{
		{"solo", keys.Pingmo, nil, 108, 9},
		{"fallback", keys.Pingmo, map[string]int{"giant_interval": -1}, 108, 9},
		{"override", keys.Pingmo, map[string]int{"giant_interval": 105}, 105, 9},
		{"double", keys.Qingping, map[string]int{"giant_interval": 105}, 18, 50},
	} {
		t.Run(tt.name, func(t *testing.T) {
			c := previewTeam(t, previewProfile(keys.Ganyu, 0), previewProfile(tt.partner, 0))
			ticks := 0
			c.Events.Subscribe(event.OnApplyAttack, func(args ...any) {
				a := args[0].(*info.AttackEvent)
				if a.Info.ActorIndex != 0 || a.Info.AttackTag != attacks.AttackTagElementalBurst {
					return
				}
				if want := 122 + 8 + ticks*tt.interval; c.F != want {
					t.Fatalf("tick %d at %d, want %d", ticks, c.F, want)
				}
				if tt.partner == keys.Pingmo {
					weaponNear(t, a.Info.Mult, 7.5888)
					weaponNear(t, a.Snapshot.Stats[attributes.DmgP], 0)
				} else {
					weaponNear(t, a.Info.Mult, 1.264896)
					weaponNear(t, a.Snapshot.Stats[attributes.DmgP], float64(ticks/10)*.10)
				}
				ticks++
			}, "shower")
			if _, err := c.Player.ActiveChar().Burst(tt.params); err != nil {
				t.Fatal(err)
			}
			advancePreview(t, c, 1050)
			if ticks != tt.count {
				t.Fatalf("got %d icicles, want %d", ticks, tt.count)
			}
		})
	}
}

func TestPreview7350HuTaoDamage(t *testing.T) {
	c := previewTeam(t, previewProfile(keys.HuTao, 4), previewProfile(keys.Yelan, 0))
	h := c.Player.ActiveChar()
	h.SetHPByRatio(1)
	if _, err := h.Skill(nil); err != nil {
		t.Fatal(err)
	}
	advancePreview(t, c, 30)
	for range 4 {
		if _, err := h.Attack(nil); err != nil {
			t.Fatal(err)
		}
		advancePreview(t, c, 45)
	}
	h.SetHPByRatio(.50)
	weaponNear(t, h.Stat(attributes.PyroP), .44)
	charges, bursts := 0, 0
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		switch a.Info.Abil {
		case "Charge Attack":
			charges++
			weaponNear(t, a.Info.Mult, 2.42565*1.05)
			weaponNear(t, a.Info.FlatDmg, (3*.30+3.10)*a.Snapshot.Stats.TotalATK()+.0333*h.MaxHP())
			weaponNear(t, a.Snapshot.Stats[attributes.DmgP], .20)
		case "Spirit Soother (Low HP)":
			bursts++
			weaponNear(t, a.Info.Mult, 6.1744)
			weaponNear(t, a.Info.FlatDmg, 4.50*a.Snapshot.Stats.TotalATK())
			weaponNear(t, a.Snapshot.Stats[attributes.PyroP], .44)
		}
	}, "hutao-damage")
	if _, err := h.ChargeAttack(nil); err != nil {
		t.Fatal(err)
	}
	advancePreview(t, c, 45)
	if _, err := h.Burst(nil); err != nil {
		t.Fatal(err)
	}
	advancePreview(t, c, 70)
	if charges != 1 || bursts != 1 {
		t.Fatalf("got %d charged attacks, %d low HP bursts", charges, bursts)
	}
	weaponNear(t, h.Stat(attributes.PyroP), .44)
}

func TestPreview7350HalfHP(t *testing.T) {
	c := previewTeam(t, previewProfile(keys.Xiao, 4), previewProfile(keys.HuTao, 0))
	x, h := c.Player.ByIndex(0), c.Player.ByIndex(1)
	for _, tt := range []struct{ hp, def, pyro float64 }{
		{.499, 1, .44}, {.50, 0, .44}, {.75, 0, .33}, {.751, 0, 0},
	} {
		x.SetHPByRatio(tt.hp)
		h.SetHPByRatio(tt.hp)
		weaponNear(t, x.Stat(attributes.DEFP), tt.def)
		weaponNear(t, h.Stat(attributes.PyroP), tt.pyro)
	}
}

func TestPreview7350XiaoSkill(t *testing.T) {
	c := previewTeam(t, previewProfile(keys.Xiao, 0))
	hits := 0
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if a.Info.AttackTag == attacks.AttackTagElementalArt {
			weaponNear(t, a.Info.Mult, 4.5504*1.80)
			weaponNear(t, a.Snapshot.Stats[attributes.DmgP], .15*float64(hits))
			hits++
		}
	}, "xiao-skill")
	for range 2 {
		if _, err := c.Player.ActiveChar().Skill(nil); err != nil {
			t.Fatal(err)
		}
		advancePreview(t, c, 40)
	}
	if hits != 2 {
		t.Fatalf("got %d skill hits", hits)
	}
}

func TestPreview7350ZhongliBurst(t *testing.T) {
	c := previewTeam(t, previewProfile(keys.Zhongli, 4))
	z := c.Player.ActiveChar()
	hits := 0
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if a.Info.AttackTag == attacks.AttackTagElementalBurst {
			weaponNear(t, a.Info.Mult, 8.9972)
			weaponNear(t, a.Info.FlatDmg, .33*z.MaxHP())
			weaponNear(t, a.Snapshot.Stats[attributes.DmgP], 2.0)
			hits++
		}
	}, "zhongli-burst")
	if _, err := z.Burst(nil); err != nil {
		t.Fatal(err)
	}
	advancePreview(t, c, 110)
	if hits != 1 {
		t.Fatalf("got %d meteor hits", hits)
	}
}
