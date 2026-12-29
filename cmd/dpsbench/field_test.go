package main

import (
	"context"
	"encoding/csv"
	"fmt"
	"io"
	"math"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"testing"

	"github.com/genshinsim/gcsim/pkg/gcs/ast"
	"github.com/genshinsim/gcsim/pkg/simulator"
)

// TestPublishedFieldScripts replays the report through gcsim's ordinary worker
// and all of its aggregators. It intentionally does not call trial or use the
// bench's damage observers. Set KIRARA_FIELD_REPORT to the report directory.
func TestPublishedFieldScripts(t *testing.T) {
	root := os.Getenv("KIRARA_FIELD_REPORT")
	if root == "" {
		t.Skip("set KIRARA_FIELD_REPORT to replay an exported campaign")
	}
	f, err := os.Open(filepath.Join(root, "teams.csv"))
	if err != nil {
		t.Fatal(err)
	}
	defer f.Close()
	reader := csv.NewReader(f)
	header, err := reader.Read()
	if err != nil {
		t.Fatal(err)
	}
	header[0] = strings.TrimPrefix(header[0], "\ufeff")
	idx := map[string]int{}
	for i, name := range header {
		idx[strings.ReplaceAll(name, " ", "")] = i
	}
	type record struct{ team, carry, n, seed, key string }
	entries := map[string]record{}
	// Keep the budget limits independent of the Python report generator.
	// Free carries can start at zero. A discounted C1 also lowers the cap.
	type driver struct {
		label, key string
		low, high  int
	}
	column := "主C"
	drivers := []driver{
		{"桑多涅", "sandrone", 1, 48}, {"奥黛塔", "odette", 1, 48},
		{"薇丝纳", "vesna", 1, 48}, {"米提亚", "mitya", 1, 48},
		{"安娜", "anastasya", 1, 48}, {"赛诺", "cyno", 1, 48},
		{"莱欧斯利", "wriothesley", 1, 48},
	}
	if _, ok := idx["站场角色"]; ok {
		column = "站场角色"
		drivers = []driver{
			{"甘雨", "ganyu", 1, 47}, {"胡桃", "hutao", 1, 47},
			{"魈", "xiao", 1, 47}, {"刻晴", "keqing", 0, 41},
			{"烟绯", "yanfei", 0, 41}, {"重云", "chongyun", 0, 41},
			{"青枰", "qingping", 0, 41}, {"萍末", "pingmo", 1, 48},
			{"钟离", "zhongli", 1, 48}, {"申鹤", "shenhe", 1, 47},
			{"夜兰", "yelan", 1, 48}, {"闲云", "xianyun", 1, 47},
			{"神里绫华", "kamisatoayaka", 1, 47}, {"达妮卡", "danica", 1, 48},
		}
	}
	byLabel := make(map[string]driver)
	for _, d := range drivers {
		byLabel[d.label] = d
	}
	for {
		row, err := reader.Read()
		if err == io.EOF {
			break
		}
		if err != nil {
			t.Fatal(err)
		}
		get := func(label string) string {
			i, ok := idx[label]
			if !ok {
				t.Fatalf("no report column %q", label)
			}
			return row[i]
		}
		d, ok := byLabel[get(column)]
		if !ok {
			t.Fatalf("unexpected driver %q", get(column))
		}
		g, err := strconv.Atoi(get("实投"))
		if err != nil || g < d.low || g > d.high {
			t.Fatalf("%s: invalid budget %q", d.key, get("实投"))
		}
		k := fmt.Sprintf("%s-%d", d.key, g)
		prev, exists := entries[k]
		if score := parseDPS(t, get("队伍DPS")); !exists || score > parseDPS(t, prev.team) {
			entries[k] = record{get("队伍DPS"), get("个人DPS"), get("复测场次"), get("起始种子"), get("队伍ID")}
		}
	}
	for _, d := range drivers {
		for g := d.low; g <= d.high; g++ {
			if _, ok := entries[fmt.Sprintf("%s-%d", d.key, g)]; !ok {
				t.Fatalf("missing driver-budget pair %s-%d", d.key, g)
			}
		}
	}
	for _, d := range drivers {
		name := d.key
		for _, g := range []int{d.low, 4, 12, d.high} {
			id := fmt.Sprintf("%s-%d", name, g)
			t.Run(id, func(t *testing.T) {
				ref := entries[id]
				n, err := strconv.Atoi(ref.n)
				if err != nil || n < 2 || n > 10000 {
					t.Fatalf("invalid sample count %q", ref.n)
				}
				seed, err := strconv.ParseInt(ref.seed, 10, 64)
				if err != nil {
					t.Fatal(err)
				}
				data, err := os.ReadFile(filepath.Join(root, "scripts", id+".gcsim"))
				if err != nil {
					t.Fatal(err)
				}
				text := string(data)
				file := ast.NewFile()
				cfg, program, err := simulator.Parse(file, text)
				if err != nil {
					t.Fatal(err)
				}
				if cfg.Settings.Iterations != n || cfg.Settings.Duration != 120 ||
					cfg.Settings.IgnoreBurstEnergy || cfg.Settings.DamageMode || len(cfg.Settings.CollectStats) > 0 ||
					len(cfg.Characters) != 4 || len(cfg.Targets) != 1 || cfg.Characters[0].Base.Key.String() != name {
					t.Fatal("unexpected squad or simulation settings")
				}
				seeds := make([]int64, n)
				for i := range seeds {
					seeds[i] = seed + int64(i)
				}
				cfg.Settings.NumberOfWorkers = 1
				result, err := simulator.RunWithSeededConfig(context.Background(), file, text, cfg, program, seeds)
				if err != nil {
					t.Fatal(err)
				}
				if len(result.Statistics.CharacterDps) != 4 {
					t.Fatalf("missing character means")
				}
				team := result.Statistics.DPS.GetMean()
				carry := result.Statistics.CharacterDps[0].GetMean()
				t.Logf("%s n=%d seed=%d team=%.4f carry=%.4f", ref.key, n, seed, team, carry)
				if !(math.Abs(team-parseDPS(t, ref.team)) <= .000501 && math.Abs(carry-parseDPS(t, ref.carry)) <= .00501) {
					t.Errorf("published %s team, %s carry", ref.team, ref.carry)
				}
			})
		}
	}
}

func parseDPS(t *testing.T, s string) float64 {
	t.Helper()
	x, err := strconv.ParseFloat(s, 64)
	if err != nil || math.IsNaN(x) || math.IsInf(x, 0) || x <= 0 {
		t.Fatalf("invalid DPS %s", s)
	}
	return x
}
