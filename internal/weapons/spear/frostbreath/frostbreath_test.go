package frostbreath

import (
	"testing"

	"github.com/genshinsim/gcsim/pkg/avatar"
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/event"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/testhelper"
)

func init() {
	testhelper.RegisterTestCharacter()
	testhelper.RegisterTestWeapon()
}

func TestRefinementValues(t *testing.T) {
	if atkBonus(1) != 0.20 || teamEnergy(1) != 6 {
		t.Fatalf("unexpected R1 values")
	}
	if atkBonus(5) != 0.40 || teamEnergy(5) != 12 {
		t.Fatalf("unexpected R5 values")
	}
}

func TestLunarCrystallizeEnergyRecipients(t *testing.T) {
	c, err := core.New(core.Opt{Seed: 1})
	if err != nil {
		t.Fatal(err)
	}
	c.Combat.SetPlayer(avatar.New(c, info.Point{}, 1))
	const holder = 1
	for i := range 4 {
		weapon := testhelper.TestWeaponKey
		if i == holder {
			weapon = keys.Frostbreath
		}
		p := testhelper.DefaultProfile(testhelper.TestCharKey, weapon)
		p.Weapon.Level, p.Weapon.MaxLevel, p.Weapon.Refine = 90, 90, 5
		if _, err := c.AddChar(p); err != nil {
			t.Fatal(err)
		}
	}
	c.Player.SetActive(0)
	if err := c.Init(); err != nil {
		t.Fatal(err)
	}
	for _, ch := range c.Player.Chars() {
		ch.Energy, ch.EnergyMax = 0, 80
	}
	for _, source := range []int{0, holder, holder} {
		c.Events.Emit(event.OnLunarCrystallize, nil, &info.AttackEvent{Info: info.AttackInfo{ActorIndex: source}})
		for i, ch := range c.Player.Chars() {
			want := 0.0
			if source == holder && i != holder {
				want = 12
			}
			if ch.Energy != want {
				t.Fatalf("reaction from slot %d: slot %d energy = %v, want %v", source, i, ch.Energy, want)
			}
		}
	}
}
