package core

import (
	"github.com/genshinsim/gcsim/pkg/catalog"
	"github.com/genshinsim/gcsim/pkg/core/info"
)

const (
	starReactionAvatar150 int32 = 10000150
	starReactionAvatar133 int32 = 10000133
	starReactionVesnaID   int32 = 10000143
	starReactionLumineID  int32 = 10000007
	// The data pipeline represents the user's 10000007-5 placeholder as the
	// Cryo Lumine skill-depot/sub-id 705.
	starReactionLumineCryoSubID int32 = 705
)

// StarReactionState is shared across all reactable targets. Both domains are
// team mechanics, so their counters must not live on an individual enemy.
type StarReactionState struct {
	PolestarBonus float64

	// Anastasya A4 modifies the shared reaction rules only at Ascension 4+.
	EnhancedVortex           bool
	PrismImmediateSettlement bool
	DiffusionBaseMultiplier  float64
	VortexUpgradeReady       int

	Enabled bool
	// Characters such as Mitya convert only Superconduct, not Cryo Swirl.
	SuperconductEnabled bool
	// Mitya replaces prism settlements with expiring beacons.
	BeaconSuperconduct bool

	SuperconductActive      bool
	SuperconductStacks      int
	SuperconductCoefficient float64

	DiffusionActive bool
	DiffusionStacks int
	DiffusionOwner  int
	DiffusionTarget info.Target
	DiffusionCycle  int
}

func isStarReactionAvatar(id, subID int32) bool {
	switch id {
	case starReactionAvatar150, starReactionAvatar133, starReactionVesnaID, 10000149:
		return true
	case starReactionLumineID:
		return subID == starReactionLumineCryoSubID
	default:
		return false
	}
}

func (c *Core) initStarReactions() {
	for _, char := range c.Player.Chars() {
		data := catalog.CharacterMap[char.Base.Key]
		if data != nil && data.Id == 10000136 {
			c.StarReactions.SuperconductEnabled = true
		}
		if data != nil && isStarReactionAvatar(int32(data.Id), int32(data.SubId)) {
			c.StarReactions.Enabled = true
			return
		}
	}
}
