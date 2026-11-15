package main

import (
	"context"
	"crypto/sha256"
	"encoding/base64"
	"encoding/csv"
	"encoding/json"
	"fmt"
	"net/http"
	"net/http/httptest"
	"os"
	"reflect"
	"strings"
	"testing"
	"time"

	influxdb2 "github.com/influxdata/influxdb-client-go/v2"
)

func TestIHVNativeFluxProducerFixture(t *testing.T) {
	encoded, err := os.ReadFile("testdata/ihv-native-transport.json")
	if err != nil {
		t.Fatal(err)
	}
	var fixture struct {
		CSV    string `json:"csv_base64"`
		SHA256 string `json:"sha256"`
	}
	if err := json.Unmarshal(encoded, &fixture); err != nil {
		t.Fatal(err)
	}
	raw, err := base64.StdEncoding.DecodeString(fixture.CSV)
	if err != nil {
		t.Fatal(err)
	}
	if fmt.Sprintf("%x", sha256.Sum256(raw)) != fixture.SHA256 {
		t.Fatal("Native fixture hash mismatch")
	}
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("Content-Type", "text/csv")
		_, _ = w.Write(raw)
	}))
	defer server.Close()
	client := influxdb2.NewClient(server.URL, "synthetic-token")
	defer client.Close()
	backend := InfluxBackend{Client: client, Org: "synthetic", Bucket: "synthetic"}
	result, err := backend.Query(context.Background(), &Query{})
	if err != nil {
		t.Fatal(err)
	}
	defer result.Close()
	want := map[interface{}]bool{"A\r\nB": true, "A\rB": true, "A\nB": true, "": true, "\"葡萄\"\\r": true, float64(42.25): true, int64(9007199254740993): true, uint64(9223372036854775810): true, false: true}
	count := 0
	for result.Next() {
		record := result.Record()
		if !want[record.Value] {
			t.Fatalf("Unexpected native value or type: %#v (%T)", record.Value, record.Value)
		}
		delete(want, record.Value)
		count++
		if record.Timestamp.Format(time.RFC3339Nano) != "2026-11-15T00:00:00.123456789Z" {
			t.Fatal("Timestamp precision changed")
		}
		if !reflect.DeepEqual(record.Meta, map[string]string{"vsn": "H02A"}) {
			t.Fatal("Native metadata changed")
		}
	}
	if result.Err() != nil || len(want) != 0 || count != 9 {
		t.Fatalf("Native fixture incomplete: rows=%d remaining=%d error=%v", count, len(want), result.Err())
	}
}

func TestIHVCSVStringTransportAndNativeTypes(t *testing.T) {
	for _, tc := range []struct {
		name, datatype, raw string
		value               interface{}
	}{
		{"crlf", "string", "A\r\nB", "A\r\nB"},
		{"bare_cr", "string", "A\rB", "A\rB"},
		{"lf", "string", "A\nB", "A\nB"},
		{"empty", "string", "", ""},
		{"unicode_quotes", "string", "\"葡萄\"\\r", "\"葡萄\"\\r"},
		{"float", "double", "42.25", 42.25},
		{"signed", "long", "9007199254740993", int64(9007199254740993)},
		{"unsigned", "unsignedLong", "9223372036854775810", uint64(9223372036854775810)},
		{"false", "boolean", "false", false},
		{"numeric_null", "double", "", nil},
	} {
		t.Run(tc.name, func(t *testing.T) {
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				if r.URL.Path != "/api/v2/query" {
					t.Errorf("Unexpected endpoint %s", r.URL.Path)
					http.Error(w, "bad request", 400)
					return
				}
				var body struct {
					Query string `json:"query"`
				}
				if err := json.NewDecoder(r.Body).Decode(&body); err != nil {
					t.Error(err)
					return
				}
				shadow := ""
				if strings.Contains(body.Query, "_ihv_value_json") {
					if _, ok := tc.value.(string); ok {
						encoded, _ := json.Marshal(tc.raw)
						shadow = string(encoded)
					}
				}
				ihvWriteCSV(t, w, tc.datatype, tc.raw, shadow)
			}))
			defer server.Close()
			client := influxdb2.NewClient(server.URL, "synthetic-token")
			defer client.Close()
			backend := InfluxBackend{Client: client, Org: "synthetic", Bucket: "synthetic"}
			results, err := backend.Query(context.Background(), &Query{})
			if err != nil {
				t.Fatal(err)
			}
			defer results.Close()
			if !results.Next() {
				t.Fatalf("Missing record: %v", results.Err())
			}
			record := results.Record()
			if !reflect.DeepEqual(record.Value, tc.value) {
				t.Fatalf("Value or native type changed: got %#v (%T), want %#v (%T)", record.Value, record.Value, tc.value, tc.value)
			}
			if record.Timestamp.Format(time.RFC3339Nano) != "2026-11-15T00:00:00.123456789Z" {
				t.Fatal("Timestamp precision changed")
			}
			if !reflect.DeepEqual(record.Meta, map[string]string{"vsn": "H02A"}) {
				t.Fatalf("Metadata changed: %v", record.Meta)
			}
			if results.Next() || results.Err() != nil {
				t.Fatalf("Unexpected trailing result: %v", results.Err())
			}
		})
	}
}

func ihvWriteCSV(t *testing.T, w http.ResponseWriter, datatype, value, shadow string) {
	w.Header().Set("Content-Type", "text/csv")
	writer := csv.NewWriter(w)
	writer.UseCRLF = true
	for _, row := range [][]string{
		{"#datatype", "string", "long", "dateTime:RFC3339", "string", datatype, "string", "string"},
		{"#group", "false", "false", "false", "true", "false", "true", "false"},
		{"#default", "_result", "", "", "", "", "", ""},
		{"", "result", "table", "_time", "_measurement", "_value", "vsn", "_ihv_value_json"},
		{"", "", "0", "2026-11-15T00:00:00.123456789Z", "synthetic", value, "H02A", shadow},
	} {
		if err := writer.Write(row); err != nil {
			t.Error(err)
		}
	}
	writer.Flush()
	if err := writer.Error(); err != nil {
		t.Error(err)
	}
}

func TestIHVInvalidEscapedStringsFailWithoutLeakingText(t *testing.T) {
	for _, encoded := range []string{"null", "123", "{}", "[1]", "{", ""} {
		t.Run(encoded, func(t *testing.T) {
			server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
				ihvWriteCSV(t, w, "string", "PRIVATE_SOURCE_TEXT", encoded)
			}))
			defer server.Close()
			client := influxdb2.NewClient(server.URL, "synthetic-token")
			defer client.Close()
			backend := InfluxBackend{Client: client, Org: "synthetic", Bucket: "synthetic"}
			result, err := backend.Query(context.Background(), &Query{})
			if err != nil {
				t.Fatal(err)
			}
			defer result.Close()
			if result.Next() {
				t.Fatal("Invalid escaped string produced a value")
			}
			if result.Err() == nil {
				t.Fatal("Invalid escaped string did not report an error")
			}
			if strings.Contains(result.Err().Error(), "PRIVATE_SOURCE_TEXT") {
				t.Fatal("Private source text reached the error")
			}
		})
	}
}
