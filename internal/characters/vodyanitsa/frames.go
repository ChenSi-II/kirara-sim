package vodyanitsa

// BV1iVhv6uEqd at 00:35, rounded to the nearest frame at 60 FPS. These are delays
// from the initial E cast, not intervals or extra animation lockouts.
// See PLACEHOLDER_FRAMES.md for provenance and remaining placeholders.
var microphoneAttackFrames = []int{228, 401, 580, 752, 934, 1106, 1285, 1457}
var microphoneHealFrames = []int{138, 222, 312, 398, 489, 574, 665, 748, 839, 924, 1017, 1101, 1190, 1275, 1364, 1451}

const (
	skillHitmark = 38
	skillLength  = 63
	skillCDDelay = 35
	burstCDDelay = 1
	burstHitmark = 102
	burstLength  = 105
)
