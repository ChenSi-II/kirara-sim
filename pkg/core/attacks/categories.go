package attacks

func (t AttackTag) IsSkillOrBurst() bool {
	return t == AttackTagElementalArt || t == AttackTagElementalArtHold || t == AttackTagElementalBurst
}

func (t AttackTag) IsNormalChargedPlunge() bool {
	return t == AttackTagNormal || t == AttackTagExtra || t == AttackTagPlunge
}
