package hutao

// Condition exposes the current Paramita window to GCSL and read-only
// diagnostics. Unspent shadows expire with the window, even if no new E
// has reset the internal counters yet.
func (c *char) Condition(fields []string) (any, error) {
	if len(fields) > 0 && (fields[0] == "shadows" || fields[0] == "paramita-charges") {
		if !c.StatModIsActive(paramitaBuff) {
			return 0, nil
		}
		if fields[0] == "shadows" {
			return c.shadows, nil
		}
		return c.charges, nil
	}
	return c.Character.Condition(fields)
}
