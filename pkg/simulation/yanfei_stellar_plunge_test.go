package simulation_test

import (
	"testing"

	"github.com/genshinsim/gcsim/pkg/core/keys"
	"github.com/genshinsim/gcsim/pkg/core/player"
)

// The Stellar Swirl jump state permits exactly one low or high plunge,
// using the existing Yanfei animation and damage tables.
func TestYanfeiStellarLanding(t *testing.T) {
	for _, high := range []bool{false, true} {
		c := previewTeam(t, previewProfile(keys.Yanfei, 6))
		ch := c.Player.ActiveChar()
		if _, err := ch.HighPlungeAttack(nil); err == nil {
			t.Fatal("plunge from ground")
		}
		c.Status.Add(player.StellarSwirlAirborneBuff, 60)
		if _, err := ch.Jump(nil); err != nil {
			t.Fatal(err)
		}
		if c.Player.Airborne() != player.AirborneStellarSwirl {
			t.Fatal("stellar jump did not lift Yanfei")
		}
		plunge := ch.LowPlungeAttack
		if high {
			plunge = ch.HighPlungeAttack
		}
		if _, err := plunge(nil); err != nil {
			t.Fatal(err)
		}
		if c.Player.Airborne() != player.Grounded {
			t.Fatal("missing landing")
		}
		if _, err := plunge(nil); err == nil {
			t.Fatal("second plunge on the same jump")
		}
	}
}
