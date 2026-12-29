package mitya

// BV1hJx167Ehe at 00:50. 60 FPS, rounded from absolute timestamps.
const (
	firstNormalHit    = 23
	dashLength        = 27
	tapHit            = 27
	tapLength         = 34 // end from the full-beacon E1 sample
	holdHit           = 42
	holdLength        = 51
	recastHit         = 32
	burstLength       = 106
	steadyBurstLength = 114
	burstHit          = 124 // measured from Q input, even in the EQ column
	burstOverflow     = 169
	skillCDDelay      = 26
	burstCDDelay      = 3
	recastDetonation  = 48
	steadyDetonation  = 1602
	beaconTravel      = 14
	tailRecovery      = 15
	tailDecision      = 12

	// Ordinary attacks beyond N1, ordinary charged attacks and the stance
	// toggle were not timed.
	normalHit    = 18
	normalFrames = 42
	chargeHit    = 30
	chargeFrames = 60
	switchFrames = 50
)

var steadyHits = [...]int{116, 205, 293, 382, 471, 560, 649, 737, 826, 915, 1004, 1093, 1182, 1270, 1359, 1448, 1537}

// The full-beacon refresh sample only records the first five ticks.
var recastHits = [...]int{117, 204, 291, 379, 468}

// Direct Z2, then Z3 hits including the final shot. Use the observed full
// C0/C1 samples for the corresponding strings. Actual length depends on
// the live beacon supply, including gains while channeling.
type chargeTiming struct {
	direct int
	hits   []int
}

var (
	single      = chargeTiming{32, []int{85}}
	fourPlusOne = chargeTiming{29, []int{69, 87, 107, 131, 158}}
	fivePlusOne = chargeTiming{31, []int{71, 88, 106, 124, 144, 173}}
	longChannel = chargeTiming{32, []int{68, 88, 106, 122, 142, 158, 180, 198, 216, 234, 252, 269, 288, 310, 327, 358}}
)
