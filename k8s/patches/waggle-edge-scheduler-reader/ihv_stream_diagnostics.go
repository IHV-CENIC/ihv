package interfacing

import (
	"bufio"
	"context"
	"errors"
	"io"
	"net"
	"syscall"
	"time"

	"github.com/waggle-sensor/edge-scheduler/pkg/logger"
)

// ihvCountingReader preserves Read results while measuring consumed stream bytes.
type ihvCountingReader struct {
	reader io.Reader
	bytes  int64
}

func (r *ihvCountingReader) Read(p []byte) (int, error) {
	n, err := r.reader.Read(p)
	r.bytes += int64(n)
	return n, err
}

// ihvStreamErrorClass never formats the error message or the subscription target.
func ihvStreamErrorClass(err error) string {
	switch {
	case errors.Is(err, bufio.ErrTooLong):
		return "scanner_token_limit"
	case errors.Is(err, io.ErrUnexpectedEOF):
		return "unexpected_eof"
	case errors.Is(err, context.DeadlineExceeded):
		return "deadline"
	case errors.Is(err, context.Canceled):
		return "canceled"
	case errors.Is(err, syscall.ECONNRESET):
		return "connection_reset"
	}
	var networkError net.Error
	if errors.As(err, &networkError) && networkError.Timeout() {
		return "timeout"
	}
	return "other"
}

func ihvLogStreamReadError(err error, started time.Time, headers time.Duration, events, bytes int64) {
	logger.Error.Printf("[IHV_STREAM_DIAGNOSTIC] phase=read error_class=%s error_type=%T elapsed_ms=%d headers_ms=%d events=%d bytes=%d",
		ihvStreamErrorClass(err), err, time.Since(started).Milliseconds(), headers.Milliseconds(), events, bytes)
}
