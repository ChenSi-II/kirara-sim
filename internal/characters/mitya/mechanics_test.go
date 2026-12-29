package mitya

import (
	"math"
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
	"github.com/genshinsim/gcsim/pkg/enemy"
	"github.com/genshinsim/gcsim/pkg/reactable"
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
	p := testhelper.DefaultProfile(keys.Mitya, testhelper.TestWeaponKey)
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

func TestBeaconGenerationAndExpiry(t *testing.T) {
	for _, hold := range []bool{false, true} {
		t.Run(map[bool]string{false: "steady", true: "overload"}[hold], func(t *testing.T) {
			c, ch, _ := setupTiming(t, 0)
			p := map[string]int{}
			if hold {
				p["hold"] = 1
			}
			ch.Skill(p)
			c.Events.Emit(event.OnStarSuperconduct, nil, &info.AttackEvent{})
			first := 90
			if hold {
				first = 33
			}
			advanceTo(t, c, first-1)
			if ch.beaconCount() != 0 {
				t.Fatal("beacon too early")
			}
			advanceTo(t, c, first)
			if ch.beaconCount() != 1 || !c.StarReactions.SuperconductActive || !c.Player.ByIndex(1).StatusIsActive(reactable.PolestarFieldKey) {
				t.Fatal("first beacon/domain missing")
			}
			advanceTo(t, c, 360)
			want := 2
			if hold {
				want = 4
			}
			if ch.beaconCount() != want {
				t.Fatalf("beacons %d want %d", ch.beaconCount(), want)
			}
			advanceTo(t, c, 961)
			if ch.beaconCount() != 0 || c.StarReactions.SuperconductActive || c.Player.ByIndex(1).StatusIsActive(reactable.PolestarFieldKey) {
				t.Fatal("beacons/domain failed to expire")
			}
		})
	}
}

func TestBeaconFieldReleasesAndReopens(t *testing.T) {
	c, ch, _ := setupTiming(t, 0)
	e := c.Combat.PrimaryTarget().(info.Enemy)
	ally := c.Player.ByIndex(1)
	apply := func(actor int, ele attributes.Element, gauge info.Durability) {
		c.Events.Emit(event.OnElementApplied, e, &info.AttackEvent{
			Info: info.AttackInfo{ActorIndex: actor, Element: ele, Durability: gauge},
		})
	}
	check := func(active bool, stacks int, bonus float64) {
		t.Helper()
		if c.StarReactions.SuperconductActive != active || ally.StatusIsActive(reactable.PolestarFieldKey) != active ||
			e.ResistModIsActive(reactable.StellarConductShredKey) != active || len(c.Combat.Gadgets()) != 0 {
			t.Fatalf("at %df: wrong beacon field lifetime or created a prism", c.F)
		}
		if ch.Tags[reactable.PolestarFieldStacksKey] != stacks || c.StarReactions.SuperconductCoefficient != reactable.StellarconductMult[stacks] {
			t.Fatalf("at %df: expected %d layers, coefficient %g", c.F, stacks, c.StarReactions.SuperconductCoefficient)
		}
		for _, stat := range []attributes.Stat{attributes.CryoP, attributes.ElectroP} {
			if got := ally.Stat(stat); math.Abs(got-bonus) > 1e-8 {
				t.Fatalf("at %df: %s bonus = %g, want %g", c.F, stat, got, bonus)
			}
		}
	}
	apply(0, attributes.Cryo, 25) // before the first beacon
	ch.addBeacon()
	apply(0, attributes.Electro, 25)
	apply(0, attributes.Cryo, 25) // same actor and frame
	apply(1, attributes.Cryo, 25) // separate actor
	advanceTo(t, c, 10)
	apply(0, attributes.Electro, 0)
	apply(1, attributes.Pyro, 25)
	advanceTo(t, c, 120)
	ch.addBeacon()
	ch.spendBeacon()
	apply(0, attributes.Cryo, 25)
	advanceTo(t, c, 239)
	check(true, 0, .2)
	advanceTo(t, c, 240)
	check(true, 3, .31)
	apply(1, attributes.Cryo, 25)
	advanceTo(t, c, 250)
	ch.spendBeacon()
	check(false, 3, 0)
	advanceTo(t, c, 260)
	ch.addBeacon()
	apply(1, attributes.Cryo, 25)
	advanceTo(t, c, 479)
	check(true, 3, .2)
	advanceTo(t, c, 480)
	check(true, 0, .2)
	advanceTo(t, c, 500)
	check(true, 1, .29)
	for i := 0; i < 15; i++ {
		advanceTo(t, c, c.F+10)
		apply(0, attributes.Cryo, 25)
	}
	advanceTo(t, c, 740)
	check(true, 12, .4)
	advanceTo(t, c, 860)
	check(false, 12, 0)
	advanceTo(t, c, 980)
	check(false, 0, 0)
}

func TestBeaconFieldExpiryOnSameFrameAsNewBeacon(t *testing.T) {
	c, ch, _ := setupTiming(t, 0)
	c.StarReactions.PrismImmediateSettlement = true
	c.Tasks.Add(ch.addBeacon, 600)
	ch.addBeacon()
	if c.StarReactions.SuperconductCoefficient != 1 {
		t.Fatal("creating a beacon should not grant a prism's immediate settlement")
	}
	advanceTo(t, c, 839)
	if c.StarReactions.SuperconductCoefficient != 1 {
		t.Fatal("old field kept settling after expiry")
	}
	advanceTo(t, c, 840)
	if c.StarReactions.SuperconductCoefficient != 1.45 {
		t.Fatal("new field must settle in 240f with Anastasya's extra layer")
	}
}

func TestBeaconExpiryIgnoresHolderHitlag(t *testing.T) {
	c, ch, _ := setupTiming(t, 0)
	ch.addBeacon()
	advanceTo(t, c, 300)
	ch.ApplyHitlag(0, 10)
	advanceTo(t, c, 600)
	if ch.beaconCount() != 0 || c.StarReactions.SuperconductActive || ch.StatusIsActive(reactable.PolestarFieldKey) {
		t.Fatal("character hitlag extended an expired beacon field")
	}
}

func TestCapRefreshOverflowAndReplacement(t *testing.T) {
	c, ch, hits := setupTiming(t, 0)
	ch.Skill(nil)
	for i := 0; i < 4; i++ {
		ch.addBeacon()
	}
	advanceTo(t, c, 100)
	ch.addBeacon()
	advanceTo(t, c, 101)
	if ch.beaconCount() != 4 || len(hits["Steady Core Beacon"]) != 1 {
		t.Fatal("overflow should consume only the incoming beacon")
	}
	advanceTo(t, c, 601)
	if ch.beaconCount() != 4 {
		t.Fatal("overflow must refresh all beacon lifetimes")
	}
	ch.ResetActionCooldown(action.ActionSkill)
	ch.Skill(map[string]int{"hold": 1})
	advanceTo(t, c, 649)
	if ch.beaconCount() != 0 || len(hits["Steady Core Detonation"]) != 1 {
		t.Fatal("replacing steady core must detonate all carried beacons")
	}
	advanceTo(t, c, 721)
	if len(hits["Steady Core"]) != 6 {
		t.Fatalf("old core kept attacking: %v", hits["Steady Core"])
	}
}
func TestOverloadChargeSpendsAndInterrupts(t *testing.T) {
	c, ch, hits := setupTiming(t, 0)
	ch.Skill(map[string]int{"hold": 1})
	ch.addBeacon()
	ch.addBeacon()
	a, err := ch.ChargeAttack(map[string]int{"duration": 300})
	if err != nil {
		t.Fatal(err)
	}
	advanceTo(t, c, 69)
	if ch.beaconCount() != 1 || len(hits["Gradation Beacon"]) != 1 {
		t.Fatal("special charge did not spend once")
	}
	a.OnRemoved(0)
	advanceTo(t, c, 301)
	if ch.beaconCount() != 1 || len(hits["Gradation Beacon"]) != 1 {
		t.Fatal("interrupted charge kept consuming")
	}
}
func TestCoreBuffsFollowActiveCharacter(t *testing.T) {
	c, ch, _ := setupTiming(t, 2)
	ally := c.Player.ByIndex(1)
	baseSelf := ch.Stat(attributes.EM)
	baseAlly := ally.Stat(attributes.EM)
	baseConvertible := ally.NonExtraStat(attributes.EM)
	baseCD := ch.Stat(attributes.CD)
	ch.Skill(map[string]int{"hold": 1})
	if ch.Stat(attributes.EM)-baseSelf != 234 || ally.Stat(attributes.EM) != baseAlly {
		t.Fatal("overload EM applies to the active character only")
	}
	if ch.Stat(attributes.CD)-baseCD < .399 {
		t.Fatal("C1 crit damage missing")
	}
	c.Player.SetActive(1)
	if ch.Stat(attributes.EM) != baseSelf || ally.Stat(attributes.EM)-baseAlly != 234 {
		t.Fatal("buff did not follow swap")
	}
	if ally.NonExtraStat(attributes.EM)-baseConvertible != 234 {
		t.Fatal("C2's fixed EM must be available to Sucrose A4")
	}
}
func TestGenerationRefreshDoesNotMultiplyStreams(t *testing.T) {
	c, ch, _ := setupTiming(t, 0)
	for i := 0; i < 10; i++ {
		c.Events.Emit(event.OnStarSuperconduct, nil, &info.AttackEvent{})
	}
	advanceTo(t, c, 180)
	if ch.beaconCount() != 2 {
		t.Fatalf("overlapping generation: %d", ch.beaconCount())
	}
}

func TestStarBaseBonusAndC6UseSeparateFactors(t *testing.T) {
	c, ch, _ := setupTiming(t, 6)
	a := &info.AttackEvent{Info: info.AttackInfo{AttackTag: attacks.AttackTagReactionStarSuperconduct}}
	c.Events.Emit(event.OnApplyAttack, a)
	want := min(.14, ch.Stat(attributes.EM)*.00028)
	if math.Abs(a.Info.BaseDmgBonus-want) > 1e-9 || a.Info.Elevation != .2 {
		t.Fatalf("wrong factors: %+v", a.Info)
	}
	if ch.ReactBonus(a.Info) != 0 {
		t.Fatal("base bonus incorrectly added to reaction-bonus bucket")
	}
}
func TestCoreC4TriggersEveryFiveIncludingExpiry(t *testing.T) {
	c, ch, hits := setupTiming(t, 4)
	ch.Skill(nil)
	for i := 0; i < 4; i++ {
		ch.addBeacon()
	}
	ch.addBeacon()
	ch.addBeacon()
	advanceTo(t, c, 1)
	if len(hits["Core Fission C4"]) != 0 {
		t.Fatal("early C4")
	}
	// Five overflow consumptions in total; initial C1 beacon means two above.
	for i := 0; i < 3; i++ {
		ch.addBeacon()
	}
	advanceTo(t, c, 2)
	if len(hits["Core Fission C4"]) != 1 {
		t.Fatalf("C4 missing: %v", hits)
	}
	// Refresh all carried beacons shortly before natural core expiry.
	advanceTo(t, c, 1400)
	for i := 0; i < 5; i++ {
		ch.addBeacon()
	}
	advanceTo(t, c, 1602)
	if len(hits["Steady Core Detonation"]) != 1 || len(hits["Core Fission C4"]) != 2 {
		t.Fatalf("expiry failed to consume/C4: %v", hits)
	}
}

func TestLatestCoreSwitchKeepsBeaconsLifetimeAndCooldown(t *testing.T) {
	c, ch, _ := setupTiming(t, 0)
	ch.Skill(nil)
	ch.addBeacon()
	until := ch.reactorUntil
	advanceTo(t, c, 26)
	if until != 1500 || ch.Cooldown(action.ActionSkill) != 1080 {
		t.Fatalf("latest duration/CD: %d/%d", until, ch.Cooldown(action.ActionSkill))
	}
	advanceTo(t, c, 89)
	if ok, _ := ch.ActionReady(action.ActionSkill, nil); ok {
		t.Fatal("switch permitted before 1.5s")
	}
	advanceTo(t, c, 90)
	if ok, _ := ch.ActionReady(action.ActionSkill, nil); !ok {
		t.Fatal("switch blocked by normal E cooldown")
	}
	ch.Skill(nil)
	if !ch.overloaded || ch.reactorUntil != until || ch.beaconCount() != 1 || ch.Cooldown(action.ActionSkill) != 1016 {
		t.Fatal("switch rebuilt core or reset ordinary CD")
	}
	advanceTo(t, c, 180)
	ch.Skill(nil)
	if ch.overloaded || ch.beaconCount() != 1 {
		t.Fatal("return to steady failed")
	}
	advanceTo(t, c, 360)
	if ok, _ := ch.ActionReady(action.ActionSkill, nil); ok {
		t.Fatal("six-second recast window did not close")
	}
}
func TestSteadyDetonationUsesEMAndLatestC4(t *testing.T) {
	c, ch, _ := setupTiming(t, 4)
	ch.Skill(nil)
	ch.addBeacon()
	n := ch.beaconCount()
	var det, extra *info.AttackInfo
	c.Events.Subscribe(event.OnEnemyDamage, func(args ...any) {
		a := args[1].(*info.AttackEvent)
		copy := a.Info
		switch a.Info.Abil {
		case "Steady Core Detonation":
			det = &copy
		case "Core Fission C4":
			extra = &copy
		}
	}, "latest-scaling")
	ch.finishCore(0)
	ch.reactorUntil = c.F + 100
	ch.onConsumed(5)
	advanceTo(t, c, 1)
	if det == nil || !det.UseEM || math.Abs(det.Mult-skillParams[ch.TalentLvlSkill()][4]*float64(n)) > 1e-9 {
		t.Fatalf("detonation not EM: %+v", det)
	}
	if extra == nil || extra.Mult != 3 || !extra.UseEM {
		t.Fatalf("C4 latest scaling: %+v", extra)
	}
}
