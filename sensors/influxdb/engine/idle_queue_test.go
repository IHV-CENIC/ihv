package tsm1

import (
	"context"
	"crypto/sha256"
	"os"
	"path/filepath"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"github.com/influxdata/influxdb/v2/models"
	"github.com/influxdata/influxdb/v2/pkg/limiter"
	"github.com/influxdata/influxdb/v2/tsdb"
	"github.com/prometheus/client_golang/prometheus"
	dto "github.com/prometheus/client_model/go"
	"github.com/stretchr/testify/require"
)

// Reproduce a completed native full compaction whose last planner gauge survives
// the compact-to-idle worker shutdown. No metric value is seeded by the test.
func TestIHV_CompletedCompactionIdleShutdownClearsQueue(t *testing.T) {
	root := t.TempDir()
	series := NewSeriesFile(t, root)
	defer series.Close()
	opts := tsdb.NewEngineOptions()
	opts.Config.WALDir = filepath.Join(root, "wal")
	opts.SeriesIDSets = seriesIDSets([]*tsdb.SeriesIDSet{})
	opts.CompactionLimiter = limiter.NewFixed(2)
	shard := tsdb.NewShard(9911, filepath.Join(root, "shard"), filepath.Join(root, "wal"), series, opts)
	require.NoError(t, shard.Open(context.Background()))
	defer shard.Close()
	engine, err := shard.Engine()
	require.NoError(t, err)
	e := engine.(*Engine)

	// Build two genuine TSM files while the level planner is stopped.
	e.SetCompactionsEnabled(false)
	e.enableSnapshotCompactions()
	for batch := 0; batch < 2; batch++ {
		points := make([]models.Point, 200)
		for i := range points {
			points[i] = models.MustNewPoint("native_idle", models.NewTags(map[string]string{"host": "fixture"}), map[string]interface{}{"value": float64(batch*200 + i)}, time.Unix(int64(batch*200+i+1), 0))
		}
		require.NoError(t, shard.WritePoints(context.Background(), points))
		require.NoError(t, e.WriteSnapshot())
	}
	require.Len(t, e.FileStore.Stats(), 2)
	start := time.Now()
	e.SetCompactionsEnabled(true)
	e.CompactionPlan.ForceFull()
	_, _, _, full, _ := e.PlanCompactions()
	require.Len(t, full, 1)
	queued := e.Stats.Queued.With(prometheus.Labels{levelKey: levelFull})
	readGauge := func() float64 {
		metric := &dto.Metric{}
		require.NoError(t, queued.Write(metric))
		return metric.GetGauge().GetValue()
	}
	require.Equal(t, float64(1), readGauge())
	var workers sync.WaitGroup
	require.True(t, e.compactFull(full[0].Group, &workers))
	workers.Wait()
	require.Len(t, e.FileStore.Stats(), 1)
	require.Equal(t, int64(0), atomic.LoadInt64(&e.activeCompactions.full))
	idle, reason := e.IsIdle()
	require.True(t, idle, reason)
	require.Equal(t, float64(1), readGauge(), "native plan must leave the reported stale gauge before shutdown")

	// Preserve the complete native data and exercise the real idle-shard entry point.
	key := []byte("native_idle,host=fixture#!~#value")
	values, err := e.FileStore.Read(key, time.Unix(1, 0).UnixNano())
	require.NoError(t, err)
	require.Len(t, values, 400)
	for i, value := range values {
		require.Equal(t, time.Unix(int64(i+1), 0).UnixNano(), value.UnixNano())
		require.Equal(t, float64(i), value.Value())
	}
	path := e.FileStore.Stats()[0].Path
	before, err := os.ReadFile(path)
	require.NoError(t, err)
	require.NoError(t, shard.Free())
	after, err := os.ReadFile(path)
	require.NoError(t, err)
	require.Equal(t, sha256.Sum256(before), sha256.Sum256(after))
	require.Nil(t, e.done)
	t.Logf("native compact-to-idle: two TSM files -> one, active=0, idle=true, elapsed=%s, queued-after-stop=%v", time.Since(start), readGauge())
	require.Zero(t, readGauge(), "completed idle shard must not retain queued work after its workers stop")

	// A single TSM with a real tombstone must still be planned when re-enabled.
	require.NoError(t, e.FileStore.DeleteRange([][]byte{key}, time.Unix(51, 0).UnixNano(), time.Unix(51, 0).UnixNano()))
	idle, _ = e.IsIdle()
	require.False(t, idle, "a tombstone makes the single file require compaction")
	e.SetCompactionsEnabled(true)
	l1, l2, l3, full, opt := e.PlanCompactions()
	planned := append(append(append(append(l1, l2...), l3...), full...), opt...)
	require.Len(t, planned, 1, "single-file tombstone work must remain visible at its native planning level")
	queuedTotal := func() float64 {
		var total float64
		for _, level := range []string{level1, level2, level3, levelFull, levelOpt} {
			metric := &dto.Metric{}
			require.NoError(t, e.Stats.Queued.With(prometheus.Labels{levelKey: level}).Write(metric))
			total += metric.GetGauge().GetValue()
		}
		return total
	}
	require.Equal(t, float64(1), queuedTotal())
	e.SetCompactionsEnabled(false)
	require.Zero(t, queuedTotal())
	e.CompactionPlan.Release([]CompactionGroup{planned[0].Group})
	t.Log("single-file tombstone work is visible after re-enable; stopped workers clear the queue without hiding the file")
}
