package simulation_test

import (
	"fmt"
	"math"
	"strings"
	"testing"

	"github.com/genshinsim/gcsim/pkg/avatar"
	"github.com/genshinsim/gcsim/pkg/catalog"
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/construct"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
	"github.com/genshinsim/gcsim/pkg/core/player/shield"
	"github.com/genshinsim/gcsim/pkg/enemy"
	"github.com/genshinsim/gcsim/pkg/gcs/ast"
	"github.com/genshinsim/gcsim/pkg/gcs/eval"
	"github.com/genshinsim/gcsim/pkg/gcs/parser"
	"github.com/genshinsim/gcsim/pkg/simulation"
	"github.com/genshinsim/gcsim/pkg/testhelper"
)

func previewProfile(k keys.Char, cons int) info.CharacterProfile {
	p := testhelper.DefaultProfile(k, testhelper.TestWeaponKey)
	p.Base.Cons = cons
	p.Talents = info.TalentProfile{Attack: 10, Skill: 10, Burst: 10}
	return p
}

func previewTeam(t *testing.T, profiles ...info.CharacterProfile) *core.Core {
	t.Helper()
	c, err := core.New(core.Opt{Seed: 42})
	if err != nil {
		t.Fatal(err)
	}
	c.Combat.SetPlayer(avatar.New(c, info.Point{}, 1))
	c.Combat.AddEnemy(enemy.New(c, info.EnemyProfile{Level: 90, Pos: info.Coord{Y: 1, R: 1}}))
	c.Combat.DefaultTarget = c.Combat.Enemy(0).Key()
	for _, p := range profiles {
		if _, err := c.AddChar(p); err != nil {
			t.Fatal(err)
		}
	}
	c.Player.SetActive(0)
	if err := c.Init(); err != nil {
		t.Fatal(err)
	}
	return c
}

func advancePreview(t *testing.T, c *core.Core, n int) {
	t.Helper()
	for range n {
		c.F++
		if err := c.Tick(); err != nil {
			t.Fatal(err)
		}
	}
}

func TestPreview7350Stats(t *testing.T) {
	for _, test := range []struct {
		k            keys.Char
		hp, atk, def float64
		asc          attributes.Stat
		bonus        float64
	}{
		{keys.Pingmo, 12368, 359, 811, attributes.CD, .884}, {keys.Qingping, 9081, 268, 570, attributes.ATKP, .24},
	} {
		stats, err := character.AvatarBaseStat(info.CharacterBase{Key: test.k, Level: 90, MaxLevel: 90}, catalog.CharacterMap[test.k])
		if err != nil {
			t.Fatal(err)
		}
		for k, want := range map[attributes.Stat]float64{attributes.BaseHP: test.hp, attributes.BaseATK: test.atk, attributes.BaseDEF: test.def} {
			weaponNear(t, math.Round(stats[k]), want)
		}
		weaponNear(t, stats[test.asc], test.bonus)
	}
	for _, test := range []struct {
		k     keys.Weapon
		atk   float64
		stat  attributes.Stat
		value float64
	}{
		{keys.Carpio, 674, attributes.CR, 22.1}, {keys.Jiegui, 476, attributes.CD, 110.3},
	} {
		s, err := character.WeaponBaseStat(info.WeaponProfile{Key: test.k, Level: 90, MaxLevel: 90}, catalog.WeaponMap[test.k])
		if err != nil {
			t.Fatal(err)
		}
		weaponNear(t, math.Round(s[attributes.BaseATK]), test.atk)
		weaponNear(t, math.Round(s[test.stat]*1000)/10, test.value)
	}
}

func TestPreview7350Rites(t *testing.T) {
	c := previewTeam(t, previewProfile(keys.HuTao, 0), previewProfile(keys.Keqing, 0), previewProfile(keys.Yelan, 0))
	if !c.Player.ActiveChar().MinorRite {
		t.Fatal("missing minor rite")
	}
	count := 0
	c.Events.Subscribe(event.OnMajorRite, func(...any) { count++ }, "test")
	cast := func(frame, actor int) { c.F = frame; c.Player.SetActive(actor); c.Events.Emit(event.OnSkill) }
	cast(1, 0)
	cast(100, 1)
	cast(581, 2)
	if count != 0 {
		t.Fatal("same polarity or late cast triggered")
	}
	cast(1061, 0)
	cast(1100, 2)
	if count != 1 {
		t.Fatal("8s boundary or cooldown failed", count)
	}
	cast(2140, 1)
	cast(2141, 2)
	if count != 2 {
		t.Fatal("18s boundary", count)
	}
	c.F = 3940
	if !c.Player.ByIndex(0).MajorRite() {
		t.Fatal("expired early")
	}
	c.F++
	if c.Player.ByIndex(0).MajorRite() {
		t.Fatal("lasted over 30s")
	}
	off := previewProfile(keys.Qingping, 0)
	off.Params["qixuan"] = 0
	c = previewTeam(t, previewProfile(keys.Xiao, 0), off)
	if c.Player.ActiveChar().MinorRite || c.Player.ByIndex(1).IsQixuan() {
		t.Fatal("disabled quest granted a rite")
	}
	c = previewTeam(t, previewProfile(keys.Zhongli, 1))
	cast(1, 0)
	cast(2, 0)
	if c.Player.ActiveChar().MinorRite || c.Player.ActiveChar().MajorRite() {
		t.Fatal("dual-polarity character paired with self")
	}
}

func TestPreview7350Equipment(t *testing.T) {
	p := previewProfile(keys.Pingmo, 0)
	p.Weapon.Key = keys.Carpio
	p.Weapon.Refine = 5
	p.Sets[keys.EmpyreanSojourn] = 4
	q := previewProfile(keys.Qingping, 0)
	q.Sets[keys.EmpyreanSojourn] = 4
	c := previewTeam(t, p, q, previewProfile(keys.Amber, 0))
	h, m, other := c.Player.ByIndex(0), c.Player.ByIndex(1), c.Player.ByIndex(2)
	h.Energy = 0
	atk := m.Stat(attributes.ATKP)
	c.Events.Emit(event.OnSkill)
	weaponNear(t, m.Stat(attributes.ATKP)-atk, .40)
	c.Player.SetActive(1)
	weaponHit(c, 1, attacks.AttackTagNormal)
	weaponHit(c, 1, attacks.AttackTagPlunge)
	weaponNear(t, h.Energy, 2)
	weaponNear(t, m.Stat(attributes.CryoP), .48)
	c.F = 120
	weaponHit(c, 1, attacks.AttackTagExtra)
	weaponNear(t, h.Energy, 4)
	weaponHit(c, 0, attacks.AttackTagElementalArt)
	weaponHit(c, 1, attacks.AttackTagElementalBurst)
	weaponNear(t, m.Stat(attributes.CryoP), .78)
	weaponNear(t, other.Stat(attributes.PyroP), .48)
	weaponNear(t, m.Stat(attributes.PhyP), 0)
	c.F = 360
	weaponNear(t, m.Stat(attributes.CryoP), .30)
	c.F = 720
	weaponNear(t, m.Stat(attributes.CryoP), 0)

	p = previewProfile(keys.Zhongli, 0)
	p.Weapon.Key = keys.Jiegui
	p.Weapon.Refine = 1
	c = previewTeam(t, p, q, previewProfile(keys.Amber, 0))
	h, m, other = c.Player.ByIndex(0), c.Player.ByIndex(1), c.Player.ByIndex(2)
	h.BaseStats[attributes.HP] = 50000
	c.Events.Emit(event.OnShielded, &shield.Tmpl{ActorIndex: 1})
	weaponNear(t, h.Stat(attributes.DmgP), 0)
	c.Events.Emit(event.OnShielded, &shield.Tmpl{ActorIndex: 0})
	c.Player.SetActive(1)
	weaponNear(t, h.Stat(attributes.DmgP), .42)
	weaponNear(t, m.Stat(attributes.DmgP), .42)
	weaponNear(t, other.Stat(attributes.DmgP), 0)
	c.F = 1200
	weaponNear(t, m.Stat(attributes.DmgP), 0)
}

func TestPreview7350DustPerTarget(t *testing.T) {
	c := previewTeam(t, previewProfile(keys.Pingmo, 2), previewProfile(keys.Yanfei, 0), previewProfile(keys.Amber, 0))
	m := c.Player.ActiveChar()
	if _, err := m.Burst(nil); err != nil {
		t.Fatal(err)
	}
	c.Player.SetActive(1)
	hit := func(i int, tag attacks.AttackTag) float64 {
		a := &info.AttackEvent{Info: info.AttackInfo{ActorIndex: i, AttackTag: tag}}
		c.Events.Emit(event.OnEnemyHit, c.Combat.PrimaryTarget(), a)
		return a.Info.FlatDmg
	}
	weaponNear(t, hit(1, attacks.AttackTagElementalArt), 0)
	weaponNear(t, hit(2, attacks.AttackTagNormal), 0)
	for range 3 {
		weaponNear(t, hit(1, attacks.AttackTagNormal), 1.31328*1.6*m.TotalAtk())
	}
	weaponNear(t, hit(1, attacks.AttackTagNormal), 0)
	weaponNear(t, hit(2, attacks.AttackTagElementalBurst), .87552*1.6*m.TotalAtk())
}

func TestPreview7350Rotations(t *testing.T) {
	for _, test := range []struct {
		a, b, wa, wb, actions, want string
		cons                        int
	}{
		{"pingmo", "qingping", "carpio", "apprenticesnotes", "pingmo skill, burst, attack:4, charge; qingping skill, burst, attack:3, charge;", "Qingping: Capture", 0},
		{"qingping", "pingmo", "apprenticesnotes", "carpio", "qingping skill, burst; pingmo burst, attack:4, charge, attack:5;", "Pingmo: Zither", 6},
		{"xianyun", "xiao", "apprenticesnotes", "carpio", "xianyun skill, high_plunge, burst; xiao skill, burst, jump, high_plunge;", "Xiao: Feather", 6},
		{"yelan", "hutao", "huntersbow", "jiegui", "yelan burst; hutao skill, attack:4, charge, burst;", "Exquisite Breakthrough Barb", 2},
		{"zhongli", "yanfei", "jiegui", "apprenticesnotes", "zhongli skill[hold=1,destroy_after=30]; yanfei burst, attack, charge, attack, charge;", "Zhongli: Polar Resonance", 6},
		{"chongyun", "shenhe", "wastergreatsword", "jiegui", "shenhe skill; chongyun skill, charge[spins=2];", "Chongyun: Coordinated Spirit Blade", 6},
		{"keqing", "qingping", "dullblade", "apprenticesnotes", "keqing skill, burst, attack, charge;", "Keqing: Star Slash", 6},
		{"ganyu", "pingmo", "huntersbow", "carpio", "ganyu burst[giant_interval=105], skill, aim;", "Celestial Shower (Giant)", 6},
		{"ganyu", "qingping", "huntersbow", "apprenticesnotes", "ganyu burst, skill, aim;", "Frostflake Arrow Bloom (Extra)", 6},
	} {
		t.Run(test.a+"-"+test.b, func(t *testing.T) {
			var input strings.Builder
			input.WriteString("options duration=12;\ntarget lvl=90 resist=.1 pos=0,1;\ntarget lvl=90 resist=.1 pos=1,0;\n")
			for i, key := range []string{test.a, test.b} {
				fmt.Fprintf(&input, "%s char lvl=90/90 cons=%d talent=10,10,10;\n%s add weapon=%q refine=1 lvl=90/90;\n", key, test.cons, key, []string{test.wa, test.wb}[i])
			}
			fmt.Fprintf(&input, "active %s;\n%s\n", test.a, test.actions)
			f := ast.NewFile()
			cfg, program, err := parser.New(f, input.String()).Parse()
			if err != nil || len(cfg.Errors) > 0 {
				t.Fatalf("parse %v %v", err, cfg.Errors)
			}
			c, err := core.New(core.Opt{Seed: 1, Debug: true, Delays: info.Delays{Swap: 12}})
			if err != nil {
				t.Fatal(err)
			}
			evaluator, err := eval.NewEvaluator(f, program, c)
			if err != nil {
				t.Fatal(err)
			}
			sim, err := simulation.New(cfg, evaluator, c)
			if err != nil {
				t.Fatal(err)
			}
			hits := map[string]int{}
			assisted := 0
			c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
				a := args[1].(*info.AttackEvent)
				if args[2].(float64) > 0 {
					hits[a.Info.Abil]++
					if a.Info.Abil == "Xiao: Feather" {
						weaponNear(t, a.Info.Mult, 2.5)
					}
					if a.Info.AttackTag == attacks.AttackTagPlunge && a.Info.FlatDmg > 0 {
						assisted++
					}
				}
			}, "test")
			if _, err = sim.Run(); err != nil {
				t.Fatal(err)
			}
			if test.b == "xiao" && (assisted != 2 || hits["Starwicker"] != 4 || hits["Xiao: Feather"] != 4) {
				t.Fatalf("expected two A4 targets, two Starwicker waves and two feathers on two enemies, got %d and %v", assisted, hits)
			}
			if hits[test.want] == 0 {
				t.Fatalf("no %q in %v", test.want, hits)
			}
		})
	}
}

func TestPreview7350OptOut(t *testing.T) {
	p := previewProfile(keys.Keqing, 0)
	p.Params["qixuan"] = 0
	c := previewTeam(t, p, previewProfile(keys.Yelan, 0))
	weaponNear(t, c.Player.ActiveChar().ActionStam(action.ActionCharge, nil), 25)
	c = previewTeam(t, previewProfile(keys.Keqing, 0), previewProfile(keys.Yelan, 0))
	weaponNear(t, c.Player.ActiveChar().ActionStam(action.ActionCharge, nil), 20)
}

func TestPreview7350QingpingCapture(t *testing.T) {
	c := previewTeam(t, previewProfile(keys.Qingping, 0), previewProfile(keys.Ganyu, 0))
	c.Combat.AddEnemy(enemy.New(c, info.EnemyProfile{Level: 90, Pos: info.Coord{X: 1, R: 1}}))
	q, g := c.Player.ByIndex(0), c.Player.ByIndex(1)
	var hits []float64
	c.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if a.Info.Abil == "Qingping: Capture" {
			hits = append(hits, a.Info.Mult)
		}
	}, "capture")
	total := func(m *character.CharWrapper) float64 {
		return m.Stat(attributes.CR) + m.Stat(attributes.ER) + m.Stat(attributes.DmgP)
	}
	qBase, gBase := total(q), total(g)
	if _, err := q.Skill(nil); err != nil {
		t.Fatal(err)
	}
	advancePreview(t, c, 60)
	if _, err := q.Burst(nil); err != nil {
		t.Fatal(err)
	}
	advancePreview(t, c, 52)
	if len(hits) != 0 {
		t.Fatalf("captured before Phoenix hit: %v", hits)
	}
	advancePreview(t, c, 1)
	if len(hits) != 2 {
		t.Fatalf("first capture: %v", hits)
	}
	for _, m := range hits {
		weaponNear(t, m, 2.16+6+4.032)
	}
	// Skill hit plus four burst stones, first capture left one white stone.
	weaponNear(t, total(q)-qBase, .25)
	weaponNear(t, total(g)-gBase, 0)
	g.AddStatus("qixuan-major", 1800, false)
	q.AddStatus("qixuan-major", 1800, false)
	weaponNear(t, total(g)-gBase, .15)
	hit := func(i int) {
		c.Events.Emit(event.OnEnemyDamage, c.Combat.PrimaryTarget(), &info.AttackEvent{Info: info.AttackInfo{ActorIndex: i, AttackTag: attacks.AttackTagNormal}}, 1., false)
	}
	hit(1)
	hit(1)
	advancePreview(t, c, 9)
	hit(0)
	advancePreview(t, c, 50)
	hit(1)
	if len(hits) != 2 {
		t.Fatal("cooldown bypassed", hits)
	}
	advancePreview(t, c, 1)
	hit(1)
	advancePreview(t, c, 1)
	if len(hits) != 4 {
		t.Fatalf("second capture: %v", hits)
	}
	for _, m := range hits[2:] {
		weaponNear(t, m, 2.16)
	}
	for c.F < 900 {
		hit(0)
		hit(1)
		advancePreview(t, c, 1)
		if c.F == 899 {
			weaponNear(t, total(q)-qBase, 3*6*.05)
			weaponNear(t, total(g)-gBase, 3*6*.03)
		}
	}
	weaponNear(t, total(q), qBase)
	weaponNear(t, total(g), gBase)
}

func TestPreview7350PingmoInfusion(t *testing.T) {
	c := previewTeam(t, previewProfile(keys.Pingmo, 6), previewProfile(keys.Yanfei, 0))
	m := c.Player.ActiveChar()
	if _, err := m.Burst(nil); err != nil {
		t.Fatal(err)
	}
	for i := 0; i < 8; i++ {
		a := &info.AttackEvent{Info: info.AttackInfo{ActorIndex: 0, AttackTag: attacks.AttackTagNormal, Element: attributes.Physical}}
		a.Snapshot = m.Snapshot(&a.Info)
		c.Events.Emit(event.OnEnemyHit, c.Combat.PrimaryTarget(), a)
		mult := 0.
		if i < 3 {
			mult += 1.5504 * 1.6
		}
		if i < 7 {
			mult += 5
		}
		if (a.Info.Element == attributes.Hydro) != (i < 7) {
			t.Fatalf("hit %d element %v", i+1, a.Info.Element)
		}
		weaponNear(t, a.Info.FlatDmg, mult*m.TotalAtk())
	}
	c.Player.SetActive(1)
	c.F = 1200
	a := &info.AttackEvent{Info: info.AttackInfo{ActorIndex: 1, AttackTag: attacks.AttackTagNormal}}
	c.Events.Emit(event.OnEnemyHit, c.Combat.PrimaryTarget(), a)
	weaponNear(t, a.Info.FlatDmg, 0)
}

func TestPreview7350DamageTaken(t *testing.T) {
	hit := func(c *core.Core) float64 {
		ch := c.Player.ActiveChar()
		before := ch.CurrentHP()
		a := info.AttackEvent{Info: info.AttackInfo{SourceIsSim: true, ActorIndex: -1, Abil: "Test", FlatDmg: 100, Element: attributes.Pyro}}
		a.Snapshot.CharLvl = 90
		c.Combat.Player().HandleAttack(&a)
		return before - ch.CurrentHP()
	}
	c := previewTeam(t, previewProfile(keys.Xiao, 4))
	m := c.Player.ActiveChar()
	m.SetHPByRatio(1)
	full := hit(c)
	if full <= 0 {
		t.Fatal("test attack did not hit")
	}
	if _, err := m.Burst(nil); err != nil {
		t.Fatal(err)
	}
	weaponNear(t, hit(c), full*.5)
	m.SetHPByRatio(.4)
	low := hit(c)
	m.DeleteStatus("xiaoburst")
	weaponNear(t, low, hit(c)*.30)

	c = previewTeam(t, previewProfile(keys.HuTao, 6), previewProfile(keys.Yelan, 0))
	m = c.Player.ActiveChar()
	m.SetHPByRatio(1)
	full = hit(c)
	m.SetHPByRatio(.51)
	c.Player.Drain(info.DrainInfo{ActorIndex: 0, Amount: .02 * m.MaxHP(), External: true})
	weaponNear(t, hit(c), full/9)
	a := info.AttackEvent{Info: info.AttackInfo{ActorIndex: 0, AttackTag: attacks.AttackTagNormal}}
	a.Snapshot.Stats[attributes.CR] = 1.6
	m.ApplyAttackMods(&a, c.Combat.PrimaryTarget())
	weaponNear(t, a.Snapshot.Stats[attributes.CD], .9)
	c.Player.Drain(info.DrainInfo{ActorIndex: 0, Amount: 2 * m.MaxHP(), External: true})
	weaponNear(t, m.CurrentHPRatio(), .4)
	c.F = 600
	weaponNear(t, hit(c), full)
}

func TestPreview7350HuTaoHealing(t *testing.T) {
	for _, n := range []int{1, 2, 3, 6} {
		c := previewTeam(t, previewProfile(keys.HuTao, 0), previewProfile(keys.Yelan, 0))
		for i := 1; i < n; i++ {
			c.Combat.AddEnemy(enemy.New(c, info.EnemyProfile{Level: 90, Pos: info.Coord{X: float64(i), R: 1}}))
		}
		h := c.Player.ActiveChar()
		h.SetHPByRatio(.4)
		heals := 0
		c.Events.Subscribe(event.OnHeal, func(...any) { heals++ }, "count-heals")
		if _, err := h.Burst(nil); err != nil {
			t.Fatal(err)
		}
		advancePreview(t, c, 66)
		if heals != min(5, n) {
			t.Fatalf("%d heals for %d targets", heals, n)
		}
		weaponNear(t, h.CurrentHPRatio(), min(1., .4+.136*float64(max(n, 2))))
		weaponNear(t, h.Stat(attributes.PyroP), .44)
		advancePreview(t, c, 480)
		want := .33
		if n >= 3 {
			want = 0
		}
		weaponNear(t, h.Stat(attributes.PyroP), want)
	}
}

func TestPreview7350GanyuBlooms(t *testing.T) {
	for _, partner := range []keys.Char{keys.Pingmo, keys.Qingping} {
		c := previewTeam(t, previewProfile(keys.Ganyu, 0), previewProfile(partner, 0))
		var blooms, extra []float64
		c.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
			a := args[1].(*info.AttackEvent)
			switch a.Info.Abil {
			case "Frostflake Arrow Bloom":
				blooms = append(blooms, a.Info.Mult)
			case "Frostflake Arrow Bloom (Extra)":
				extra = append(extra, a.Info.Mult)
			}
		}, "blooms")
		g := c.Player.ActiveChar()
		if _, err := g.Skill(nil); err != nil {
			t.Fatal(err)
		}
		advancePreview(t, c, 30)
		for range 2 {
			if _, err := g.Aimed(nil); err != nil {
				t.Fatal(err)
			}
			advancePreview(t, c, 135)
		}
		if len(blooms) != 2 {
			t.Fatal("missing bloom", blooms)
		}
		const base = 3.9168
		weaponNear(t, blooms[1], base)
		if partner == keys.Pingmo {
			weaponNear(t, blooms[0], 4*base)
			if len(extra) != 0 {
				t.Fatal(extra)
			}
		} else {
			weaponNear(t, blooms[0], base)
			if len(extra) != 1 {
				t.Fatal("expected one extra bloom", extra)
			}
			weaponNear(t, extra[0], 3*base)
		}
	}
}

func TestPreview7350YelanRefresh(t *testing.T) {
	c := previewTeam(t, previewProfile(keys.Yelan, 0))
	y := c.Player.ActiveChar()
	if _, err := y.Aimed(nil); err != nil {
		t.Fatal(err)
	}
	for _, step := range []int{239, 1} {
		advancePreview(t, c, step)
		ok, err := y.Condition([]string{"breakthrough"})
		if err != nil || ok != (c.F == 240) {
			t.Fatalf("frame %v: breakthrough %v, %v", c.F, ok, err)
		}
	}
}

func TestPreview7350YanfeiSeals(t *testing.T) {
	c := previewTeam(t, previewProfile(keys.Yanfei, 6), previewProfile(keys.Yelan, 0))
	y := c.Player.ActiveChar()
	crit, pyro := y.Stat(attributes.CR), y.Stat(attributes.PyroP)
	for _, want := range []int{2, 3, 4} {
		if _, err := y.Attack(nil); err != nil {
			t.Fatal(err)
		}
		advancePreview(t, c, 50)
		n, err := y.Condition([]string{"seal-count"})
		if err != nil || n != want {
			t.Fatalf("got %v seals, want %v (%v)", n, want, err)
		}
	}
	var charge *info.AttackEvent
	c.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if a.Info.Abil == "Charge Attack" {
			charge = a
		}
	}, "seal-test")
	if _, err := y.ChargeAttack(nil); err != nil {
		t.Fatal(err)
	}
	advancePreview(t, c, 70)
	if charge == nil {
		t.Fatal("missing charged attack")
	}
	weaponNear(t, charge.Info.Mult, 2.729248*2.4)
	weaponNear(t, charge.Snapshot.Stats[attributes.CR]-crit, .20)
	weaponNear(t, charge.Snapshot.Stats[attributes.PyroP]-pyro, .20)
	weaponNear(t, charge.Snapshot.Stats[attributes.DmgP], .20)
}

func TestPreview7350XiaoRiteRefund(t *testing.T) {
	c := previewTeam(t, previewProfile(keys.Xiao, 0), previewProfile(keys.Xianyun, 0))
	x := c.Player.ActiveChar()
	c.Player.SetActive(1)
	c.Events.Emit(event.OnSkill)
	c.Player.SetActive(0)
	if err := c.Player.Exec(action.ActionBurst, keys.Xiao, nil); err != nil {
		t.Fatal(err)
	}
	advancePreview(t, c, 36)
	weaponNear(t, x.Energy, 50)
	advancePreview(t, c, 1080)
	x.Energy = 0
	c.Player.SetActive(1)
	c.Events.Emit(event.OnSkill)
	c.Player.SetActive(0)
	c.Events.Emit(event.OnSkill)
	weaponNear(t, x.Energy, 0)
}

func TestPreview7350ZhongliRemnant(t *testing.T) {
	c := previewTeam(t, previewProfile(keys.Zhongli, 1), previewProfile(keys.Yelan, 0))
	z := c.Player.ActiveChar()
	if !z.MinorRite || z.Charges(action.ActionSkill) != 1 {
		t.Fatal("dual polarity or C1 charge count")
	}
	var hits []float64
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if a.Info.Abil == "Zhongli: Polar Resonance" {
			hits = append(hits, a.Info.Mult)
		}
	}, "resonance")
	if _, err := z.Skill(map[string]int{"destroy_after": 30}); err != nil {
		t.Fatal(err)
	}
	advancePreview(t, c, 54)
	if c.Constructs.CountByType(construct.GeoConstructZhongliSkill) != 0 {
		t.Fatal("remnant used a construct slot")
	}
	if _, err := z.Burst(nil); err != nil {
		t.Fatal(err)
	}
	advancePreview(t, c, 230)
	if c.Constructs.CountByType(construct.GeoConstructZhongliSkill) != 1 {
		t.Fatal("new stele not created")
	}
	if len(hits) != 2 {
		t.Fatalf("expected shared 1.8s cooldown, got %v", hits)
	}
	weaponNear(t, hits[0], .259) // the remnant ticks before the meteor lands
	weaponNear(t, hits[1], .259*1.39)
	if !c.Combat.Enemy(0).(info.Enemy).ResistModIsActive("zhongli-resonance-cryo") {
		t.Fatal("missing resistance shred")
	}
}

func TestPreview7350KeqingMark(t *testing.T) {
	c := previewTeam(t, previewProfile(keys.Keqing, 2), previewProfile(keys.Yelan, 0))
	k := c.Player.ActiveChar()
	c.Player.SetActive(1)
	c.Events.Emit(event.OnSkill)
	c.Player.SetActive(0)
	c.Events.Emit(event.OnSkill)
	slashes := 0
	c.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if a.Info.Abil == "Keqing: Star Slash" {
			slashes++
			weaponNear(t, a.Info.Mult, 2.8*1.25)
		}
	}, "mark")
	if _, err := k.Skill(nil); err != nil {
		t.Fatal(err)
	}
	advancePreview(t, c, 38)
	if _, err := k.Burst(nil); err != nil {
		t.Fatal(err)
	}
	advancePreview(t, c, 200)
	if slashes != 2 {
		t.Fatalf("expected initial and final slash, got %d", slashes)
	}
	for range 2 {
		if _, err := k.ChargeAttack(nil); err != nil {
			t.Fatal(err)
		}
		advancePreview(t, c, 36)
		if slashes != 3 {
			t.Fatalf("charge should consume mark once, got %d slashes", slashes)
		}
	}
}
