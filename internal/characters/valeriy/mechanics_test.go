package valeriy

import (
	"math"
	"slices"
	"testing"

	tmpl "github.com/genshinsim/gcsim/internal/template/character"

	"github.com/genshinsim/gcsim/pkg/avatar"
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/action"
	"github.com/genshinsim/gcsim/pkg/core/attacks"
	"github.com/genshinsim/gcsim/pkg/core/attributes"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/core/player/shield"
	"github.com/genshinsim/gcsim/pkg/enemy"
	"github.com/genshinsim/gcsim/pkg/testhelper"
)

type timingAlly struct{ *tmpl.Character }

func (c *timingAlly) Init() error { return nil }

func init() {
	testhelper.RegisterTestCharacter()
	testhelper.RegisterTestWeapon()
}

func setupTiming(t *testing.T, cons int) (*core.Core, *char, map[string][]int) {
	t.Helper()
	c, err := core.New(core.Opt{Seed: 1})
	if err != nil {
		t.Fatal(err)
	}
	c.Combat.SetPlayer(avatar.New(c, info.Point{}, 1))
	target := enemy.New(c, info.EnemyProfile{Level: 90, Resist: map[attributes.Element]float64{}, Pos: info.Coord{R: 1}})
	c.Combat.AddEnemy(target)
	p := testhelper.DefaultProfile(keys.Valeriy, testhelper.TestWeaponKey)
	p.Base.Cons = cons
	p.Base.Ascension = 6
	if _, err := c.AddChar(p); err != nil {
		t.Fatal(err)
	}
	if _, err := c.AddChar(testhelper.DefaultProfile(testhelper.TestCharKey, testhelper.TestWeaponKey)); err != nil {
		t.Fatal(err)
	}
	ally := c.Player.ByIndex(1)
	ally.Character = &timingAlly{tmpl.NewWithWrapper(c, ally)}
	ally.SkillCon, ally.BurstCon = 3, 5
	c.Player.SetActive(0)
	if err := c.Init(); err != nil {
		t.Fatal(err)
	}
	c.Combat.DefaultTarget = target.Key()
	hits := make(map[string][]int)
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		atk := args[1].(*info.AttackEvent)
		if atk.Info.ActorIndex == 0 {
			hits[atk.Info.Abil] = append(hits[atk.Info.Abil], c.F)
		}
	}, "record-timing")
	return c, c.Player.ByIndex(0).Character.(*char), hits
}

func advanceTo(t *testing.T, c *core.Core, frame int) {
	t.Helper()
	for c.F < frame {
		c.F++
		if err := c.Tick(); err != nil {
			t.Fatal(err)
		}
	}
}

func TestMortarTiming(t *testing.T) {
	for _, tc := range []struct {
		start            action.Action
		hit, cancel, end int
	}{
		{action.ActionSkill, 79, 38, 106},
		{action.ActionBurst, 102, 61, 133},
		{action.ActionAttack, 72, 31, 98},
	} {
		c, ch, hits := setupTiming(t, 0)
		ch.Weapon.Class = info.WeaponClassSword
		ch.potential = 40
		if err := c.Player.Exec(tc.start, keys.Valeriy, nil); err != nil {
			t.Fatal(err)
		}
		advanceTo(t, c, tc.cancel-1)
		if !c.Player.IsAnimationLocked(action.ActionCharge) {
			t.Fatalf("early charge after %v", tc.start)
		}
		advanceTo(t, c, tc.cancel)
		if c.Player.IsAnimationLocked(action.ActionCharge) || ch.NextQueueItemIsValid(keys.Valeriy, action.ActionCharge, nil) != nil {
			t.Fatalf("can't chain charge after %v", tc.start)
		}
		if err := c.Player.Exec(action.ActionCharge, keys.Valeriy, nil); err != nil {
			t.Fatal(err)
		}
		advanceTo(t, c, tc.hit+1)
		if ch.orders != 15 {
			t.Fatal("orders missing after mortar hit")
		}
		advanceTo(t, c, tc.end-1)
		if !c.Player.IsAnimationLocked(action.ActionSwap) {
			t.Fatalf("early swap after %v Z", tc.start)
		}
		advanceTo(t, c, tc.end)
		if c.Player.IsAnimationLocked(action.ActionSwap) || !slices.Equal(hits["Point-Blank Mortar"], []int{tc.hit}) {
			t.Fatalf("bad %v Z timing at %d: %v", tc.start, c.F, hits)
		}
	}
}

func TestMortarRequiresPotentialAndTapWindow(t *testing.T) {
	c, ch, hits := setupTiming(t, 0)
	ch.Weapon.Class = info.WeaponClassSword
	ch.Burst(nil)
	advanceTo(t, c, 61)
	if ch.NextQueueItemIsValid(keys.Valeriy, action.ActionCharge, nil) == nil {
		t.Fatal("Q alone must not allow a mortar without potential")
	}
	ch.potential = 40
	advanceTo(t, c, 99)
	if ch.NextQueueItemIsValid(keys.Valeriy, action.ActionCharge, nil) == nil {
		t.Fatal("after the window a sword charge still requires a normal")
	}
	ch.Attack(nil)
	advanceTo(t, c, 160)
	if !slices.Equal(hits["Normal 1"], []int{115}) || ch.potential != 40 {
		t.Fatal("late tap should stay a normal")
	}
}

func TestSingleTargetBarrage(t *testing.T) {
	c, ch, hits := setupTiming(t, 0)
	ch.Burst(nil)
	advanceTo(t, c, 913)
	want := []int{133, 199, 277, 367, 444, 521, 604, 680, 755, 834, 912}
	if !slices.Equal(hits["Thunder Shrapnel"], want) || !slices.Equal(hits["Thunder Barrage"], []int{51}) {
		t.Fatalf("single-target timings: %v", hits)
	}
}

func TestSkillPotentialShieldAndC1(t *testing.T) {
	for _, cons := range []int{0, 1, 4} {
		c, ch, _ := setupTiming(t, cons)
		ch.Skill(nil)
		want := 40.0
		if cons >= 1 {
			want = 100
		}
		if cons >= 4 {
			want = 130
		}
		if ch.potential != want {
			t.Fatalf("C%d potential %v want %v", cons, ch.potential, want)
		}
		ch.ChargeAttack(nil)
		advanceTo(t, c, mortarHit+1)
		if ch.orders != 15 || ch.potential != 0 {
			t.Fatal("special charge must spend all potential and grant orders")
		}
		advanceTo(t, c, 601)
		ch.Skill(nil)
		want = 40
		if cons >= 4 {
			want = 52
		}
		if ch.potential != want {
			t.Fatalf("first-skill bonus repeated: %v", ch.potential)
		}
	}
}
func TestBurstGainOnlyActiveOtherAndCap(t *testing.T) {
	c, ch, _ := setupTiming(t, 4)
	ch.Burst(nil)
	hit := func(actor int, ele attributes.Element) {
		c.Events.Emit(event.OnEnemyHit, c.Combat.PrimaryTarget(), &info.AttackEvent{Info: info.AttackInfo{ActorIndex: actor, Element: ele}})
	}
	hit(0, attributes.Electro)
	if ch.potential != 0 {
		t.Fatal("own hit generated potential")
	}
	c.Player.SetActive(1)
	hit(0, attributes.Electro)
	hit(1, attributes.Cryo)
	if ch.potential != 0 {
		t.Fatal("off-field/non-electro hit generated potential")
	}
	for i := 0; i < 30; i++ {
		hit(1, attributes.Electro)
	}
	if ch.potential != 104 || ch.burstGained != 104 {
		t.Fatalf("C4 cap: %v/%v", ch.potential, ch.burstGained)
	}
}
func TestOrdersFilterAndPerEnemyConsumption(t *testing.T) {
	c, ch, _ := setupTiming(t, 0)
	ch.Skill(nil)
	ch.ChargeAttack(nil)
	advanceTo(t, c, mortarHit+1)
	c.Player.SetActive(1)
	hit := func(actor int, ele attributes.Element, tag attacks.AttackTag) *info.AttackEvent {
		a := &info.AttackEvent{Info: info.AttackInfo{ActorIndex: actor, Element: ele, AttackTag: tag}}
		c.Events.Emit(event.OnEnemyHit, c.Combat.PrimaryTarget(), a)
		return a
	}
	hit(0, attributes.Electro, attacks.AttackTagNormal)
	hit(1, attributes.Cryo, attacks.AttackTagNormal)
	if ch.orders != 15 {
		t.Fatal("ineligible hit consumed orders")
	}
	for i := 0; i < 2; i++ {
		a := hit(1, attributes.Electro, attacks.AttackTagNormal)
		if a.Info.FlatDmg <= 0 {
			t.Fatal("missing flat bonus")
		}
	}
	if ch.orders != 13 {
		t.Fatal("each target must consume one order")
	}
	c.StarReactions.SuperconductActive = true
	a := hit(1, attributes.Electro, attacks.AttackTagNormal)
	if a.Info.FlatDmg != 0 || ch.orders != 13 {
		t.Fatal("ordinary damage consumed stellar orders")
	}
	a = hit(1, attributes.Electro, attacks.AttackTagReactionStarSuperconduct)
	if a.Info.FlatDmg <= 0 || ch.orders != 12 {
		t.Fatal("stellar bonus missing")
	}
}
func TestShieldOverflowCap(t *testing.T) {
	c, ch, _ := setupTiming(t, 4)
	ch.Skill(nil)
	s := c.Player.Shields.Get(shield.ValeriySkill)
	hp := s.CurrentHP()
	ch.gainPotential(13)
	ch.gainPotential(13)
	ch.gainPotential(13)
	want := hp + 20*.08*ch.TotalAtk()
	if math.Abs(s.CurrentHP()-want) > 1e-6 {
		t.Fatalf("shield HP %v want %v", s.CurrentHP(), want)
	}
}

func TestLatestOrderAdditiveScaling(t *testing.T) {
	c, ch, _ := setupTiming(t, 0)
	c.Player.SetActive(1)
	ch.orders = 15
	ch.ordersUntil = 1000
	ch.spent = 0
	for _, tc := range []struct {
		tag   attacks.AttackTag
		star  bool
		index int
	}{
		{attacks.AttackTagNormal, false, 6}, {attacks.AttackTagDirectStellarConduct, true, 7},
	} {
		c.StarReactions.SuperconductActive = tc.star
		a := &info.AttackEvent{Info: info.AttackInfo{ActorIndex: 1, Element: attributes.Electro, AttackTag: tc.tag}}
		c.Events.Emit(event.OnEnemyHit, c.Combat.PrimaryTarget(), a)
		want := normalParams[ch.TalentLvlAttack()][tc.index] * ch.TotalAtk()
		if math.Abs(a.Info.FlatDmg-want) > 1e-9 {
			t.Fatalf("order scaling %v want %v", a.Info.FlatDmg, want)
		}
	}
	if normalParams[9][6] != .43776 || normalParams[9][7] != 1.31328 {
		t.Fatal("Nanoka level 10 order values not refreshed")
	}
}
