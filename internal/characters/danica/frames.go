package danica

// BV1q9C4zAEY4 at 02:00, 60 FPS. The EA-Q column starts at Guardian's
// Resolve, not Q. Subtract the 60f transition from every Q timestamp.
const (
	skillHit      = 27
	skillCDDelay  = 23
	skillLength   = 46
	guardHit      = 45
	guardLength   = 77
	guardToBurst  = 60
	coordHit      = 7
	burstLength   = 166 - guardToBurst
	burstDuration = 1218
	burstCooldown = 1078 // 17.966s from Q input, 2f below the nominal 18s
	// Unmeasured on-field actions.
	normalHit    = 18
	normalLength = 42
	sweepLength  = 60
)

var burstHits = [...]int{168 - guardToBurst, 175 - guardToBurst, 184 - guardToBurst, 190 - guardToBurst, 238 - guardToBurst}
