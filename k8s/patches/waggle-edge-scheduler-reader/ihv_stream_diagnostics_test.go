package interfacing

import (
	"bytes"
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"os"
	"os/exec"
	"strings"
	"syscall"
	"testing"
	"time"

	"github.com/waggle-sensor/edge-scheduler/pkg/datatype"
	"github.com/waggle-sensor/edge-scheduler/pkg/logger"
)

const ihvPrivate = "IHV_PRIVATE_TARGET_PAYLOAD_AND_ERROR"

type ihvRoundTrip func(*http.Request) (*http.Response, error)

func (f ihvRoundTrip) RoundTrip(r *http.Request) (*http.Response, error) { return f(r) }

type ihvFailingReader struct{ err error }

func (r ihvFailingReader) Read([]byte) (int, error) { return 0, r.err }

type ihvTimeout struct{}

func (ihvTimeout) Error() string   { return ihvPrivate }
func (ihvTimeout) Timeout() bool   { return true }
func (ihvTimeout) Temporary() bool { return false }

type ihvLogCapture struct{ result chan string }

func (w ihvLogCapture) Write(p []byte) (int, error) {
	if strings.Contains(string(p), "[IHV_STREAM_DIAGNOSTIC]") {
		select {
		case w.result <- string(p):
		default:
		}
	}
	return len(p), nil
}

func TestIHVSubscriptionDiagnostics(t *testing.T) {
	for _, test := range []struct{ name, class string }{
		{"unexpected", "unexpected_eof"}, {"limit", "scanner_token_limit"},
		{"timeout", "timeout"}, {"reset", "connection_reset"},
		{"deadline", "deadline"}, {"unknown", "other"},
	} {
		t.Run(test.name, func(t *testing.T) {
			ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
			defer cancel()
			child := exec.CommandContext(ctx, os.Args[0], "-test.run=^TestIHVSubscriptionDiagnosticWorker$")
			child.Env = append(os.Environ(), "IHV_DIAGNOSTIC_WORKER="+test.name)
			raw, err := child.CombinedOutput()
			if err != nil {
				t.Fatalf("Diagnostic worker failed: %v\n%s", err, raw)
			}
			if bytes.Contains(raw, []byte(ihvPrivate)) {
				t.Fatalf("Private input reached logs")
			}
			if !bytes.Contains(raw, []byte("error_class="+test.class+" ")) {
				t.Fatalf("Wrong class: %s", raw)
			}
			for _, field := range []string{"phase=read ", "error_type=", "elapsed_ms=", "headers_ms=", "bytes="} {
				if !bytes.Contains(raw, []byte(field)) {
					t.Fatalf("Missing diagnostic field %s: %s", field, raw)
				}
			}
			events := "events=1 "
			if test.name == "limit" {
				events = "events=0 "
			}
			if !bytes.Contains(raw, []byte(events)) {
				t.Fatalf("Wrong accepted event count: %s", raw)
			}
		})
	}
}

func TestIHVSubscriptionDiagnosticWorker(t *testing.T) {
	mode := os.Getenv("IHV_DIAGNOSTIC_WORKER")
	if mode == "" {
		t.Skip("Child-process fixture")
	}
	logs := make(chan string, 1)
	logger.Error.SetOutput(ihvLogCapture{logs})
	logger.Debug.SetOutput(io.Discard)
	logger.Info.SetOutput(io.Discard)
	var err error
	switch mode {
	case "unexpected":
		err = fmt.Errorf("%s: %w", ihvPrivate, io.ErrUnexpectedEOF)
	case "reset":
		err = fmt.Errorf("%s: %w", ihvPrivate, syscall.ECONNRESET)
	case "timeout":
		err = ihvTimeout{}
	case "deadline":
		err = fmt.Errorf("%s: %w", ihvPrivate, context.DeadlineExceeded)
	default:
		err = errors.New(ihvPrivate)
	}
	request := NewHTTPRequest("https://user:" + ihvPrivate + "@example.invalid")
	request.c = &http.Client{Transport: ihvRoundTrip(func(*http.Request) (*http.Response, error) {
		var body io.Reader
		if mode == "limit" {
			body = strings.NewReader(strings.Repeat(ihvPrivate, 3000))
		} else {
			body = io.MultiReader(strings.NewReader("event: synthetic\ndata: "+ihvPrivate+"\n\n"), ihvFailingReader{err})
		}
		return &http.Response{StatusCode: 200, Body: io.NopCloser(body), Header: make(http.Header)}, nil
	})}
	events := make(chan datatype.Event, 2)
	if err := request.Subscribe("/api/v1/goals/"+ihvPrivate+"/stream?token="+ihvPrivate, events, false); err != nil {
		t.Fatal(err)
	}
	select {
	case line := <-logs:
		if mode != "limit" {
			select {
			case <-events:
			default:
				t.Fatal("Accepted event was not delivered")
			}
		}
		encoded, _ := json.Marshal(map[string]string{"diagnostic": line})
		fmt.Println(string(encoded))
	case <-time.After(2 * time.Second):
		t.Fatal("No safe diagnostic before reader error masking")
	}
}
