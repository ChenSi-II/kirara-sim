package simulation_test

import (
	"testing"

	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/construct"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/core/player/shield"
	"github.com/genshinsim/gcsim/pkg/enemy"
)

// Isolate impact bonuses from the character's own base stats.
func riteImpact(c *core.Core, i int, tag attacks.AttackTag, el attributes.Element) *info.AttackEvent {
	a := &info.AttackEvent{Info: info.AttackInfo{ActorIndex: i, AttackTag: tag, Element: el, Mult: 1}}
	c.Events.Emit(event.OnEnemyHit, c.Combat.PrimaryTarget(), a)
	c.Player.ByIndex(i).ApplyAttackMods(a, c.Combat.PrimaryTarget())
	return a
}

func TestPreview7352MinorRite(t *testing.T) {
	for _, tt := range []struct {
		a, b keys.Char
		want bool
	}{
		{keys.Pingmo, keys.Amber, false}, {keys.Zhongli, keys.Xingqiu, false},
		{keys.Pingmo, keys.Zhongli, true}, {keys.Pingmo, keys.Shenhe, true},
		{keys.Shenhe, keys.Yelan, false}, {keys.Chongyun, keys.Xiao, false},
		{keys.Xianyun, keys.Chongyun, true}, {keys.Shenhe, keys.Chongyun, true},
	} {
		c := previewTeam(t, previewProfile(tt.a, 0), previewProfile(tt.b, 0))
		for i, m := range c.Player.Chars() {
			if m.MinorRite != tt.want {
				t.Errorf("%s + %s, slot %d: minor=%v", tt.a, tt.b, i, m.MinorRite)
			}
			c.Player.SetActive(i)
			c.Events.Emit(event.OnSkill)
		}
		if c.Player.ActiveChar().MajorRite() != tt.want {
			t.Errorf("%s + %s: incorrect Major Rite", tt.a, tt.b)
		}
	}
}

func TestPreview7352Shenhe(t *testing.T) {
	for _, tt := range []struct {
		cons, hold, count, duration int
		bonus                       float64
	}{
		{0, 0, 5, 600, .35}, {1, 1, 10, 900, .35}, {2, 0, 7, 600, .80}, {6, 1, 10, 900, .80},
	} {
		c := previewTeam(t, previewProfile(keys.Shenhe, tt.cons), previewProfile(keys.Yelan, 0), previewProfile(keys.Chongyun, 0), previewProfile(keys.Xingqiu, 0))
		s, y := c.Player.ByIndex(0), c.Player.ByIndex(1)
		base := s.Stat(attributes.ATKP)
		c.Player.SetActive(2)
		c.Events.Emit(event.OnSkill)
		c.Player.SetActive(0)
		c.Events.Emit(event.OnSkill)
		weaponNear(t, s.Stat(attributes.ATKP)-base, .50)
		if _, err := s.Skill(map[string]int{"hold": tt.hold}); err != nil {
			t.Fatal(err)
		}
		advancePreview(t, c, 35)
		if y.Tag("shenhe-quill") != tt.count {
			t.Fatalf("C%d: got %d quills", tt.cons, y.Tag("shenhe-quill"))
		}
		for _, tag := range []attacks.AttackTag{attacks.AttackTagNormal, attacks.AttackTagExtra, attacks.AttackTagPlunge, attacks.AttackTagElementalArt, attacks.AttackTagElementalBurst} {
			a := riteImpact(c, 3, tag, attributes.Hydro)
			weaponNear(t, a.Snapshot.Stats[attributes.DmgP], tt.bonus)
			weaponNear(t, a.Info.FlatDmg, 0) // non-Qixuan Hydro cannot consume a quill
		}
		coeff := .821808
		if tt.cons >= 3 {
			coeff = .97019
		}
		for range tt.count {
			a := riteImpact(c, 1, attacks.AttackTagElementalBurst, attributes.Hydro)
			weaponNear(t, a.Info.FlatDmg, coeff*s.TotalAtk())
			if tt.cons == 6 {
				weaponNear(t, a.Snapshot.Stats[attributes.CD], .80)
			}
		}
		weaponNear(t, riteImpact(c, 1, attacks.AttackTagElementalBurst, attributes.Hydro).Info.FlatDmg, 0)
		want := 0.
		if tt.cons == 6 {
			want = coeff * s.TotalAtk()
		}
		weaponNear(t, riteImpact(c, 1, attacks.AttackTagExtra, attributes.Hydro).Info.FlatDmg, want)
		c.F = s.StatusExpiry("shenhe-quill")
		if c.F != tt.duration+3+29*tt.hold {
			t.Fatal("quill expiry", c.F)
		}
		a := riteImpact(c, 1, attacks.AttackTagExtra, attributes.Cryo)
		weaponNear(t, a.Info.FlatDmg, 0)
		weaponNear(t, a.Snapshot.Stats[attributes.DmgP], 0)
	}
}

func TestPreview7352ShenheOptOut(t *testing.T) {
	p := previewProfile(keys.Shenhe, 6)
	p.Params["qixuan"] = 0
	c := previewTeam(t, p, previewProfile(keys.Pingmo, 0))
	if _, err := c.Player.ActiveChar().Skill(nil); err != nil {
		t.Fatal(err)
	}
	advancePreview(t, c, 5)
	a := riteImpact(c, 1, attacks.AttackTagElementalArt, attributes.Hydro)
	weaponNear(t, a.Info.FlatDmg, 0)
	weaponNear(t, a.Snapshot.Stats[attributes.DmgP], .15)
	weaponNear(t, riteImpact(c, 1, attacks.AttackTagNormal, attributes.Cryo).Snapshot.Stats[attributes.DmgP], 0)
	if c.Player.ByIndex(1).Tag("shenhe-quill") != 5 {
		t.Fatal("legacy press should grant 5 quills")
	}
}

func TestPreview7352ShenheC4Threshold(t *testing.T) {
	for _, stacks := range []int{9, 10} {
		c := previewTeam(t, previewProfile(keys.Shenhe, 4), previewProfile(keys.Chongyun, 0))
		s := c.Player.ActiveChar()
		if _, err := s.Skill(map[string]int{"hold": 1}); err != nil {
			t.Fatal(err)
		}
		advancePreview(t, c, 50)
		// The first Skill hit already triggered its own Icy Quill.
		for range stacks - 1 {
			a := riteImpact(c, 1, attacks.AttackTagNormal, attributes.Cryo)
			for _, cb := range a.Callbacks {
				cb(info.AttackCB{AttackEvent: a, Target: c.Combat.PrimaryTarget()})
			}
		}
		hits := 0
		c.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
			a := args[1].(*info.AttackEvent)
			if a.Info.Abil != "Spring Spirit Summoning (Press)" {
				return
			}
			hits++
			want := s.Stat(attributes.CR)
			if stacks >= 10 {
				want++
			}
			weaponNear(t, a.Snapshot.Stats[attributes.CR], want)
		}, "shenhe-c4-threshold")
		if _, err := s.Skill(nil); err != nil {
			t.Fatal(err)
		}
		advancePreview(t, c, 6)
		if hits != 1 {
			t.Fatal("missing second skill hit")
		}
		// Press replaces the previous hold buff.
		weaponNear(t, riteImpact(c, 1, attacks.AttackTagNormal, attributes.Cryo).Snapshot.Stats[attributes.DmgP], .80)
	}
}

func TestPreview7352ChongyunField(t *testing.T) {
	c := previewTeam(t, previewProfile(keys.Chongyun, 6), previewProfile(keys.Yelan, 0))
	m := c.Player.ActiveChar()
	cd := m.Stat(attributes.CD)
	c.Player.SetActive(1)
	c.Events.Emit(event.OnSkill)
	c.Player.SetActive(0)
	c.Events.Emit(event.OnSkill)
	if _, err := m.Skill(nil); err != nil {
		t.Fatal(err)
	}
	weaponNear(t, m.Stat(attributes.CD)-cd, .6)
	blades := 0
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		if a.Info.Abil == "Chongyun: Coordinated Spirit Blade" {
			blades++
			weaponNear(t, a.Info.Mult, .4*3.65585)
			weaponNear(t, a.Snapshot.Stats[attributes.DmgP], 1)
		}
	}, "blades")
	hit := func(tag attacks.AttackTag) {
		a := &info.AttackEvent{Info: info.AttackInfo{AttackTag: tag}}
		c.Events.Emit(event.OnEnemyDamage, c.Combat.PrimaryTarget(), a, 1., false)
	}
	hit(attacks.AttackTagNormal)
	advancePreview(t, c, 40)
	c.Combat.SetPlayerPos(info.Point{X: 12})
	hit(attacks.AttackTagNormal)
	c.Combat.SetPlayerPos(info.Point{})
	hit(attacks.AttackTagPlunge)
	advancePreview(t, c, 1)
	if blades != 0 {
		t.Fatal("blade triggered outside field or on plunge")
	}
	hit(attacks.AttackTagExtra)
	advancePreview(t, c, 179)
	hit(attacks.AttackTagNormal)
	advancePreview(t, c, 1)
	hit(attacks.AttackTagNormal)
	advancePreview(t, c, 1)
	if blades != 2 {
		t.Fatalf("expected 2 blades at 3s spacing, got %d", blades)
	}
	advancePreview(t, c, 500)
	hit(attacks.AttackTagNormal)
	advancePreview(t, c, 1)
	if blades != 2 {
		t.Fatal("field expiry did not stop coordinated attacks")
	}
	weaponNear(t, m.Stat(attributes.CD), cd)
	weaponNear(t, riteImpact(c, 0, attacks.AttackTagElementalArt, attributes.Cryo).Snapshot.Stats[attributes.DmgP], 1)
	weaponNear(t, riteImpact(c, 0, attacks.AttackTagElementalBurst, attributes.Cryo).Snapshot.Stats[attributes.DmgP], 0)
}

func TestPreview7352Jiegui(t *testing.T) {
	for rank := 1; rank <= 5; rank++ {
		for _, key := range []keys.Char{keys.Zhongli, keys.Thoma} {
			p := previewProfile(key, 0)
			p.Weapon.Key, p.Weapon.Refine = keys.Jiegui, rank
			c := previewTeam(t, p, previewProfile(keys.Amber, 0), previewProfile(keys.Xiao, 0))
			h := c.Player.ActiveChar()
			h.Energy = 0
			h.BaseStats[attributes.HP] = 50000
			cap, energy := .20+.08*float64(rank), 0.
			if key == keys.Zhongli {
				cap *= 1.5
				energy = 13 + float64(rank)
			}
			gain := func() { c.Events.Emit(event.OnShielded, &shield.Tmpl{ActorIndex: 0}) }
			gain()
			weaponNear(t, h.Energy, energy)
			c.Player.SetActive(1)
			weaponNear(t, h.Stat(attributes.DmgP), cap)
			weaponNear(t, c.Player.ByIndex(1).Stat(attributes.DmgP), cap)
			weaponNear(t, c.Player.ByIndex(2).Stat(attributes.DmgP), 0)
			h.BaseStats[attributes.HP] = 20000 - h.Stat(attributes.BaseHP)*(1+h.Stat(attributes.HPP))
			weaponNear(t, h.Stat(attributes.DmgP), cap/2)
			h.Energy = 0
			c.F = 18*60 - 1
			gain()
			weaponNear(t, h.Energy, 0)
			c.F++
			gain()
			weaponNear(t, h.Energy, energy)
			c.F += 20*60 - 1
			weaponNear(t, h.Stat(attributes.DmgP), cap/2)
			c.F++
			weaponNear(t, h.Stat(attributes.DmgP), 0)
		}
	}
}

func TestPreview7352ZhongliMeteor(t *testing.T) {
	for n := 1; n <= 3; n++ {
		profiles := []info.CharacterProfile{previewProfile(keys.Zhongli, 6), previewProfile(keys.Yelan, 0), previewProfile(keys.Xingqiu, 0), previewProfile(keys.Shenhe, 0)}
		profiles[0].Weapon.Key, profiles[0].Weapon.Refine = keys.Jiegui, 1
		c := previewTeam(t, profiles[:n+1]...)
		z := c.Player.ActiveChar()
		c.Player.SetActive(1)
		c.Events.Emit(event.OnSkill)
		c.Player.SetActive(0)
		old := make([]float64, n+1)
		for i, ch := range c.Player.Chars() {
			old[i] = ch.Stat(attributes.HPP)
		}
		c.Events.Emit(event.OnBurst)
		weaponNear(t, z.Stat(attributes.HPP)-old[0], .25)
		weaponNear(t, c.Player.ByIndex(1).Stat(attributes.HPP)-old[1], .25)
		if n >= 2 {
			weaponNear(t, c.Player.ByIndex(2).Stat(attributes.HPP)-old[2], 0)
		}
		var meteor float64
		ticks := 0
		c.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
			a := args[1].(*info.AttackEvent)
			switch a.Info.Abil {
			case "Planet Befall":
				meteor = a.Info.FlatDmg
			case "Stone Stele (Tick)":
				ticks++
			}
		}, "meteor")
		if _, err := z.Burst(nil); err != nil {
			t.Fatal(err)
		}
		advancePreview(t, c, 100)
		weaponNear(t, z.Energy, 0)
		if c.Constructs.Count() != 0 {
			t.Fatal("early steles")
		}
		advancePreview(t, c, 1)
		weaponNear(t, z.Energy, 14)
		weaponNear(t, meteor, (.33+.39+.10*float64(n))*z.MaxHP())
		steles, _ := c.Constructs.ConstructsByType(construct.GeoConstructZhongliSkill)
		if len(steles) != 2 || steles[0].Key() == steles[1].Key() {
			t.Fatal("expected two distinct steles")
		}
		c.Player.SetActive(1)
		for i := range n + 1 {
			a := riteImpact(c, i, attacks.AttackTagNormal, attributes.Physical)
			if i <= 1 {
				weaponNear(t, a.Snapshot.Stats[attributes.DmgP], .5)
				weaponNear(t, a.Snapshot.Stats[attributes.CD], .8)
			} else {
				weaponNear(t, a.Snapshot.Stats[attributes.DmgP], 0)
				weaponNear(t, a.Snapshot.Stats[attributes.CD], 0)
			}
		}
		c.Combat.SetPlayerPos(info.Point{X: 30})
		weaponNear(t, riteImpact(c, 1, attacks.AttackTagNormal, attributes.Physical).Snapshot.Stats[attributes.DmgP], 0)
		advancePreview(t, c, 120)
		if ticks != 2 {
			t.Fatalf("got %d stele ticks", ticks)
		}
	}
}

func TestPreview7352XiaoCombat(t *testing.T) {
	c := previewTeam(t, previewProfile(keys.Xiao, 2), previewProfile(keys.Yelan, 0))
	x := c.Player.ActiveChar()
	atk, cd := x.Stat(attributes.ATKP), x.Stat(attributes.CD)
	if _, err := x.Burst(nil); err != nil {
		t.Fatal(err)
	}
	weaponNear(t, x.Stat(attributes.ATKP)-atk, .50)
	advancePreview(t, c, 117)
	weaponNear(t, x.Stat(attributes.CD)-cd, .40)
	advancePreview(t, c, 180)
	weaponNear(t, x.Stat(attributes.CD)-cd, 1.2)
	advancePreview(t, c, 303)
	weaponNear(t, x.Stat(attributes.ATKP), atk)
	refund := func(want float64) {
		t.Helper()
		x.Energy = 0
		c.Events.Emit(event.OnMajorRite, event.OnSkill)
		weaponNear(t, x.Energy, want)
	}
	refund(50)
	for i, gap := range []int{299, 300} {
		c.Combat.KillEnemy(i)
		c.F += gap
		refund(0)
		e := enemy.New(c, info.EnemyProfile{Level: 90, Pos: info.Coord{Y: 1, R: 1}})
		c.Combat.AddEnemy(e)
		c.Combat.DefaultTarget = e.Key()
		refund(float64(i) * 50)
	}
}

func TestPreview7352GanyuFieldAndC6(t *testing.T) {
	c := previewTeam(t, previewProfile(keys.Ganyu, 6), previewProfile(keys.Shenhe, 0), previewProfile(keys.Amber, 0))
	g, s, amber := c.Player.ByIndex(0), c.Player.ByIndex(1), c.Player.ByIndex(2)
	base := s.Stat(attributes.HydroP)
	if _, err := g.Burst(nil); err != nil {
		t.Fatal(err)
	}
	advancePreview(t, c, 122)
	weaponNear(t, s.Stat(attributes.HydroP)-base, .20)
	weaponNear(t, s.Stat(attributes.CryoP), .40)
	weaponNear(t, amber.Stat(attributes.CryoP), .20)
	weaponNear(t, amber.Stat(attributes.HydroP), 0)
	c.Combat.SetPlayerPos(info.Point{X: 20})
	weaponNear(t, s.Stat(attributes.CryoP), 0)
	weaponNear(t, amber.Stat(attributes.CryoP), 0)
	weaponNear(t, s.Stat(attributes.HydroP), base)
	c.Combat.SetPlayerPos(info.Point{})
	weaponNear(t, s.Stat(attributes.HydroP)-base, .20)
	if _, err := g.Skill(nil); err != nil {
		t.Fatal(err)
	}
	advancePreview(t, c, 30)
	hits := 0
	want := g.Stat(attributes.CD) + 1
	c.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		switch a.Info.Abil {
		case "Frostflake Arrow", "Frostflake Arrow Bloom", "Frostflake Arrow Bloom (Extra)":
			hits++
			weaponNear(t, a.Snapshot.Stats[attributes.CD], want)
		}
	}, "ganyu-c6")
	for i, n := range []int{3, 5} {
		if _, err := g.Aimed(nil); err != nil {
			t.Fatal(err)
		}
		advancePreview(t, c, 135)
		if hits != n {
			t.Fatalf("shot %d: got %d hits, expected %d", i+1, hits, n)
		}
		want = g.Stat(attributes.CD)
	}
}

func TestPreview7352KeqingOffFieldHit(t *testing.T) {
	c := previewTeam(t, previewProfile(keys.Keqing, 6), previewProfile(keys.Yelan, 0), previewProfile(keys.Amber, 0))
	k := c.Player.ActiveChar()
	cd, electro := k.Stat(attributes.CD), k.Stat(attributes.ElectroP)
	c.Player.SetActive(1)
	c.Events.Emit(event.OnSkill)
	c.Player.SetActive(0)
	c.Events.Emit(event.OnSkill)
	hit := func(actor int) {
		a := riteImpact(c, actor, attacks.AttackTagElementalArt, attributes.Electro)
		c.Events.Emit(event.OnEnemyDamage, c.Combat.PrimaryTarget(), a, 1., false)
	}
	hit(2) // no mark yet
	if _, err := k.Skill(nil); err != nil {
		t.Fatal(err)
	}
	advancePreview(t, c, 30)
	weaponNear(t, k.Stat(attributes.CD)-cd, .12)
	weaponNear(t, k.Stat(attributes.ElectroP)-electro, .06+.30)
	hit(0) // on-field hits do not grant C4
	weaponNear(t, riteImpact(c, 0, attacks.AttackTagExtra, attributes.Electro).Snapshot.Stats[attributes.DmgP], 0)
	hit(2) // a non-Qixuan ally can trigger C4
	for _, tag := range []attacks.AttackTag{attacks.AttackTagNormal, attacks.AttackTagExtra} {
		a := riteImpact(c, 0, tag, attributes.Electro)
		weaponNear(t, a.Info.Mult, 1.50)
		weaponNear(t, a.Snapshot.Stats[attributes.DmgP], .20)
	}
	weaponNear(t, riteImpact(c, 1, attacks.AttackTagElementalBurst, attributes.Hydro).Snapshot.Stats[attributes.DmgP], .20)
	weaponNear(t, riteImpact(c, 1, attacks.AttackTagNormal, attributes.Hydro).Snapshot.Stats[attributes.DmgP], 0)
	weaponNear(t, riteImpact(c, 2, attacks.AttackTagElementalBurst, attributes.Pyro).Snapshot.Stats[attributes.DmgP], 0)
	c.F += 600
	weaponNear(t, riteImpact(c, 1, attacks.AttackTagElementalBurst, attributes.Hydro).Snapshot.Stats[attributes.DmgP], 0)
}

func TestPreview7352HuTaoOneHP(t *testing.T) {
	c := previewTeam(t, previewProfile(keys.HuTao, 6), previewProfile(keys.Yelan, 0))
	h := c.Player.ActiveChar()
	h.SetHPByAmount(1)
	advancePreview(t, c, 1)
	weaponNear(t, h.CurrentHP(), 1+.40*h.MaxHP())
	h.SetHPByAmount(1)
	advancePreview(t, c, 1800)
	weaponNear(t, h.CurrentHP(), 1)
	advancePreview(t, c, 1800)
	weaponNear(t, h.CurrentHP(), 1+.40*h.MaxHP())
}

func TestPreview7352HuTaoShadowThreshold(t *testing.T) {
	for _, count := range []int{2, 3, 4} {
		c := previewTeam(t, previewProfile(keys.HuTao, 1), previewProfile(keys.Yelan, 0))
		h := c.Player.ActiveChar()
		h.SetHPByRatio(1)
		if _, err := h.Skill(nil); err != nil {
			t.Fatal(err)
		}
		advancePreview(t, c, 30)
		for range count {
			if _, err := h.Attack(nil); err != nil {
				t.Fatal(err)
			}
			advancePreview(t, c, 45)
		}
		var flat float64
		c.Events.Subscribe(event.OnEnemyHit, func(args ...any) {
			a := args[1].(*info.AttackEvent)
			if a.Info.AttackTag == attacks.AttackTagExtra {
				flat = a.Info.FlatDmg
			}
		}, "hutao-shadows")
		if _, err := h.ChargeAttack(nil); err != nil {
			t.Fatal(err)
		}
		advancePreview(t, c, 5)
		want := .60
		if count >= 3 {
			want = 3*.30 + 3.10
		}
		weaponNear(t, flat, want*h.TotalAtk())
	}
}

func TestPreview7352PingmoSharing(t *testing.T) {
	for _, cons := range []int{0, 2} {
		c := previewTeam(t, previewProfile(keys.Pingmo, cons), previewProfile(keys.Yelan, 0), previewProfile(keys.Amber, 0))
		amber := c.Player.ByIndex(2)
		base := amber.Stat(attributes.ATKP)
		c.Events.Emit(event.OnSkill)
		c.Player.SetActive(1)
		c.Events.Emit(event.OnSkill)
		want := 0.
		if cons == 2 {
			want = .30
		}
		weaponNear(t, amber.Stat(attributes.ATKP)-base, want)
	}
}
