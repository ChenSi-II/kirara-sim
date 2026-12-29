package roufengyouxian

import (
	"github.com/genshinsim/gcsim/internal/weapons/bow/breezebornerefrain"
	"github.com/genshinsim/gcsim/pkg/core"
	"github.com/genshinsim/gcsim/pkg/core/info"
	"github.com/genshinsim/gcsim/pkg/core/player/character"
)

// Both equipment keys use the same passive. Keep the legacy constructor available.
type Weapon = breezebornerefrain.Weapon

func NewWeapon(c *core.Core, ch *character.CharWrapper, p info.WeaponProfile) (info.Weapon, error) {
	return breezebornerefrain.NewWeapon(c, ch, p)
}
