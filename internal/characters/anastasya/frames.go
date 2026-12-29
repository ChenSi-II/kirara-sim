package anastasya

// BV1q9C4zAEY4 at 00:15, 00:20 and 01:00. Frames from input at 60 FPS.
const (
	mercySkillHit      = 21 // standalone. The EQ sample differs by 1f.
	skillCDDelay       = 16
	mercyBurstCDDelay  = 2
	gloryDash          = 18
	mercyReduction     = 15
	crownInterval      = 120
	mercySkillLength   = 40
	mercyToBurst       = 35
	glorySkillHit      = 49
	glorySkillLength   = 51
	mercyBurstHit      = 105 // EQ: QA 140 - Q input 35
	mercyBurstLength   = 107
	gloryBurstHit      = 112
	gloryBurstLength   = 110
	mercyBuffDuration  = 1362
	gloryBurstDuration = 942
	mercySeal          = 1089
	glorySeal          = 1512
	triumphFrames      = 36
	triumphWindow      = 683
	crownSecond        = 10
	crownExtra         = 17
)

// Absolute from tap E. Continue from the last observed tick at the talent's
// two-second cadence while the crown's lifetime is paused.
var crownHits = [...]int{162, 280, 399, 519, 638, 757, 877, 995, 1117, 1233}

// The string hits at 12,29,45,71,100,119,128,169,176,188 and ends at 205.
// Infer intermediate input boundaries by retaining N1's 12f startup.
var gloryHits = [...][]int{{12}, {12, 28}, {12}, {12, 31, 40}, {12, 19, 31}}
var gloryLengths = [...]int{17, 42, 29, 69, 48}
var glorySealReduction = [...]int{117, 228, 231, 345, 312}

// Cumulative measured QEB cancels after N2..N5: 43,70,124,187.
// N1 varies by the stage that follows. The attack has already been launched.
var gloryReleaseCancel = [...]int{6, 26, 11, 36, 30}
var firstNormalToRelease = [...]int{6, 8, 7}
var annihilationSlashes = [...]int{8, 16, 20, 29, 33}
var annihilationHits = [...]int{37, 29, 81}
var annihilationLengths = [...]int{45, 46, 107}
