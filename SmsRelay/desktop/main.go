// SMS Relay desktop: receives texts from the Android app over the local
// network and serves a browser UI (localhost only) for reading and replying.
package main

import (
	"crypto/rand"
	"crypto/subtle"
	"embed"
	"encoding/hex"
	"encoding/json"
	"flag"
	"fmt"
	"log"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"sort"
	"strconv"
	"strings"
	"sync"
	"time"
)

//go:embed web/index.html
var webFS embed.FS

// Message mirrors one row of Android's SMS content provider.
type Message struct {
	ID       int64  `json:"id"`
	ThreadID int64  `json:"threadId"`
	Address  string `json:"address"`
	Name     string `json:"name,omitempty"`
	Body     string `json:"body"`
	Date     int64  `json:"date"` // unix ms
	Type     int    `json:"type"` // 1 inbox, 2 sent, 4 outbox, 5 failed, 6 queued
}

// Outgoing is a reply typed on the desktop, waiting for the phone to send it.
type Outgoing struct {
	ID      string `json:"id"`
	Address string `json:"address"`
	Body    string `json:"body"`
	Created int64  `json:"created"`
	Status  string `json:"status"` // pending, dispatched, sent, failed
	Error   string `json:"error,omitempty"`
}

type Config struct {
	Token string `json:"token"`
	Port  int    `json:"port"`
}

type Store struct {
	mu        sync.Mutex
	dir       string
	Messages  map[int64]*Message `json:"messages"`
	Outbox    []*Outgoing        `json:"outbox"`
	lastSeen  time.Time
	dirty     bool
	outboxSig chan struct{} // closed & replaced whenever outbox gets a new pending item
	subs      map[chan struct{}]bool
}

func newStore(dir string) *Store {
	s := &Store{dir: dir, Messages: map[int64]*Message{}, outboxSig: make(chan struct{}), subs: map[chan struct{}]bool{}}
	if b, err := os.ReadFile(filepath.Join(dir, "messages.json")); err == nil {
		if err := json.Unmarshal(b, s); err != nil {
			log.Printf("could not read saved messages: %v", err)
		}
		if s.Messages == nil {
			s.Messages = map[int64]*Message{}
		}
	}
	go func() {
		for range time.Tick(2 * time.Second) {
			s.save()
		}
	}()
	return s
}

func (s *Store) save() {
	s.mu.Lock()
	if !s.dirty {
		s.mu.Unlock()
		return
	}
	b, err := json.Marshal(s)
	s.dirty = false
	s.mu.Unlock()
	if err != nil {
		log.Printf("save: %v", err)
		return
	}
	tmp := filepath.Join(s.dir, "messages.json.tmp")
	if err := os.WriteFile(tmp, b, 0o600); err == nil {
		os.Rename(tmp, filepath.Join(s.dir, "messages.json"))
	}
}

// changed marks the store dirty and wakes every browser listening on /api/events.
// Caller must hold s.mu.
func (s *Store) changed() {
	s.dirty = true
	for c := range s.subs {
		select {
		case c <- struct{}{}:
		default:
		}
	}
}

func digits(a string) string {
	var b strings.Builder
	for _, r := range a {
		if r >= '0' && r <= '9' {
			b.WriteRune(r)
		}
	}
	d := b.String()
	if len(d) > 10 {
		d = d[len(d)-10:]
	}
	return d
}

func sameNumber(a, b string) bool {
	da, db := digits(a), digits(b)
	if da == "" || db == "" {
		return strings.EqualFold(a, b)
	}
	return da == db
}

func randHex(n int) string {
	b := make([]byte, n)
	rand.Read(b)
	return hex.EncodeToString(b)
}

func loadConfig(dir string, port int) Config {
	path := filepath.Join(dir, "config.json")
	var c Config
	if b, err := os.ReadFile(path); err == nil {
		json.Unmarshal(b, &c)
	}
	if c.Token == "" {
		c.Token = randHex(12)
	}
	if port != 0 {
		c.Port = port
	}
	if c.Port == 0 {
		c.Port = 8765
	}
	b, _ := json.MarshalIndent(c, "", "  ")
	os.WriteFile(path, b, 0o600)
	return c
}

func lanIPs() []string {
	var out []string
	ifaces, _ := net.Interfaces()
	for _, i := range ifaces {
		if i.Flags&net.FlagUp == 0 || i.Flags&net.FlagLoopback != 0 {
			continue
		}
		addrs, _ := i.Addrs()
		for _, a := range addrs {
			if ipn, ok := a.(*net.IPNet); ok && ipn.IP.To4() != nil && ipn.IP.IsPrivate() {
				out = append(out, ipn.IP.String())
			}
		}
	}
	return out
}

func writeJSON(w http.ResponseWriter, v any) {
	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(v)
}

func isLoopback(r *http.Request) bool {
	host, _, err := net.SplitHostPort(r.RemoteAddr)
	if err != nil {
		return false
	}
	ip := net.ParseIP(host)
	return ip != nil && ip.IsLoopback()
}

func main() {
	portFlag := flag.Int("port", 0, "port to listen on (default 8765, remembered)")
	noBrowser := flag.Bool("no-browser", false, "don't open the browser on start")
	flag.Parse()

	cfgDir, err := os.UserConfigDir()
	if err != nil {
		cfgDir = "."
	}
	dir := filepath.Join(cfgDir, "sms-relay")
	os.MkdirAll(dir, 0o700)
	cfg := loadConfig(dir, *portFlag)
	st := newStore(dir)

	mux := http.NewServeMux()

	// ---------- phone endpoints (token required) ----------
	phone := func(h http.HandlerFunc) http.HandlerFunc {
		return func(w http.ResponseWriter, r *http.Request) {
			got := strings.TrimPrefix(r.Header.Get("Authorization"), "Bearer ")
			if subtle.ConstantTimeCompare([]byte(got), []byte(cfg.Token)) != 1 {
				http.Error(w, "bad token", http.StatusUnauthorized)
				return
			}
			st.mu.Lock()
			first := time.Since(st.lastSeen) > 90*time.Second
			st.lastSeen = time.Now()
			if first {
				st.changed()
			}
			st.mu.Unlock()
			h(w, r)
		}
	}

	mux.HandleFunc("POST /phone/sync", phone(func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			Messages []Message `json:"messages"`
		}
		if err := json.NewDecoder(http.MaxBytesReader(w, r.Body, 32<<20)).Decode(&req); err != nil {
			http.Error(w, err.Error(), 400)
			return
		}
		st.mu.Lock()
		for i := range req.Messages {
			m := req.Messages[i]
			st.Messages[m.ID] = &m
		}
		if len(req.Messages) > 0 {
			st.changed()
		}
		st.mu.Unlock()
		writeJSON(w, map[string]int{"stored": len(req.Messages)})
	}))

	// Long poll: returns pending replies as soon as there are any, or empty after ~25s.
	mux.HandleFunc("GET /phone/outbox", phone(func(w http.ResponseWriter, r *http.Request) {
		deadline := time.After(25 * time.Second)
		for {
			st.mu.Lock()
			var items []*Outgoing
			for _, o := range st.Outbox {
				if o.Status == "pending" {
					o.Status = "dispatched"
					items = append(items, o)
				}
			}
			sig := st.outboxSig
			if len(items) > 0 {
				st.changed()
			}
			st.mu.Unlock()
			if len(items) > 0 {
				writeJSON(w, map[string]any{"items": items})
				return
			}
			select {
			case <-sig:
			case <-deadline:
				writeJSON(w, map[string]any{"items": []any{}})
				return
			case <-r.Context().Done():
				return
			}
		}
	}))

	mux.HandleFunc("POST /phone/ack", phone(func(w http.ResponseWriter, r *http.Request) {
		var req struct {
			ID    string `json:"id"`
			OK    bool   `json:"ok"`
			Error string `json:"error"`
		}
		if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
			http.Error(w, err.Error(), 400)
			return
		}
		st.mu.Lock()
		for _, o := range st.Outbox {
			if o.ID == req.ID {
				if req.OK {
					o.Status = "sent"
				} else {
					o.Status, o.Error = "failed", req.Error
				}
			}
		}
		st.changed()
		st.mu.Unlock()
		writeJSON(w, map[string]bool{"ok": true})
	}))

	// ---------- browser UI (this computer only) ----------
	local := func(h http.HandlerFunc) http.HandlerFunc {
		return func(w http.ResponseWriter, r *http.Request) {
			if !isLoopback(r) {
				http.Error(w, "the UI is only available on this computer", http.StatusForbidden)
				return
			}
			h(w, r)
		}
	}

	mux.HandleFunc("GET /{$}", local(func(w http.ResponseWriter, r *http.Request) {
		b, _ := webFS.ReadFile("web/index.html")
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		w.Write(b)
	}))

	type Thread struct {
		ID      int64    `json:"id"`
		Address string   `json:"address"`
		Name    string   `json:"name"`
		Last    *Message `json:"last"`
		Unread  bool     `json:"unread"`
	}

	mux.HandleFunc("GET /api/state", local(func(w http.ResponseWriter, r *http.Request) {
		st.mu.Lock()
		defer st.mu.Unlock()
		byThread := map[int64]*Thread{}
		for _, m := range st.Messages {
			t := byThread[m.ThreadID]
			if t == nil {
				t = &Thread{ID: m.ThreadID, Address: m.Address}
				byThread[m.ThreadID] = t
			}
			if t.Last == nil || m.Date > t.Last.Date {
				t.Last = m
			}
			if m.Name != "" {
				t.Name = m.Name
			}
		}
		threads := make([]*Thread, 0, len(byThread))
		for _, t := range byThread {
			threads = append(threads, t)
		}
		sort.Slice(threads, func(i, j int) bool { return threads[i].Last.Date > threads[j].Last.Date })
		writeJSON(w, map[string]any{
			"threads":   threads,
			"outbox":    st.Outbox,
			"phoneSeen": st.lastSeen.UnixMilli(),
			"connected": time.Since(st.lastSeen) < 60*time.Second,
			"setup":     map[string]any{"ips": lanIPs(), "port": cfg.Port, "token": cfg.Token},
		})
	}))

	mux.HandleFunc("GET /api/thread", local(func(w http.ResponseWriter, r *http.Request) {
		id, _ := strconv.ParseInt(r.URL.Query().Get("id"), 10, 64)
		st.mu.Lock()
		var msgs []*Message
		for _, m := range st.Messages {
			if m.ThreadID == id {
				msgs = append(msgs, m)
			}
		}
		st.mu.Unlock()
		sort.Slice(msgs, func(i, j int) bool {
			if msgs[i].Date != msgs[j].Date {
				return msgs[i].Date < msgs[j].Date
			}
			return msgs[i].ID < msgs[j].ID
		})
		writeJSON(w, map[string]any{"messages": msgs})
	}))

	mux.HandleFunc("POST /api/send", local(func(w http.ResponseWriter, r *http.Request) {
		var req struct{ Address, Body string }
		if err := json.NewDecoder(r.Body).Decode(&req); err != nil || strings.TrimSpace(req.Address) == "" || strings.TrimSpace(req.Body) == "" {
			http.Error(w, "address and body required", 400)
			return
		}
		o := &Outgoing{ID: randHex(8), Address: strings.TrimSpace(req.Address), Body: req.Body, Created: time.Now().UnixMilli(), Status: "pending"}
		st.mu.Lock()
		st.Outbox = append(st.Outbox, o)
		// keep the outbox from growing forever
		if len(st.Outbox) > 200 {
			st.Outbox = st.Outbox[len(st.Outbox)-200:]
		}
		close(st.outboxSig)
		st.outboxSig = make(chan struct{})
		st.changed()
		st.mu.Unlock()
		writeJSON(w, o)
	}))

	mux.HandleFunc("POST /api/outbox/clear", local(func(w http.ResponseWriter, r *http.Request) {
		id := r.URL.Query().Get("id")
		st.mu.Lock()
		kept := st.Outbox[:0]
		for _, o := range st.Outbox {
			if o.ID != id {
				kept = append(kept, o)
			}
		}
		st.Outbox = kept
		st.changed()
		st.mu.Unlock()
		writeJSON(w, map[string]bool{"ok": true})
	}))

	// Server-sent events: tells the page to refresh when anything changes.
	mux.HandleFunc("GET /api/events", local(func(w http.ResponseWriter, r *http.Request) {
		fl, ok := w.(http.Flusher)
		if !ok {
			http.Error(w, "streaming unsupported", 500)
			return
		}
		w.Header().Set("Content-Type", "text/event-stream")
		w.Header().Set("Cache-Control", "no-cache")
		c := make(chan struct{}, 1)
		st.mu.Lock()
		st.subs[c] = true
		st.mu.Unlock()
		defer func() { st.mu.Lock(); delete(st.subs, c); st.mu.Unlock() }()
		tick := time.NewTicker(20 * time.Second)
		defer tick.Stop()
		fmt.Fprint(w, "data: hello\n\n")
		fl.Flush()
		for {
			select {
			case <-c:
				fmt.Fprint(w, "data: changed\n\n")
			case <-tick.C:
				fmt.Fprint(w, ": ping\n\n") // also lets the page notice the phone going quiet
				fmt.Fprint(w, "data: tick\n\n")
			case <-r.Context().Done():
				return
			}
			fl.Flush()
		}
	}))

	addr := fmt.Sprintf(":%d", cfg.Port)
	ln, err := net.Listen("tcp", addr)
	if err != nil {
		log.Fatalf("cannot listen on %s: %v (is SMS Relay already running?)", addr, err)
	}
	ui := fmt.Sprintf("http://localhost:%d/", cfg.Port)
	fmt.Println("SMS Relay desktop is running.")
	fmt.Println("  Open:        ", ui)
	fmt.Println("  Phone setup: enter one of these addresses in the Android app:")
	for _, ip := range lanIPs() {
		fmt.Printf("                %s:%d\n", ip, cfg.Port)
	}
	fmt.Println("  Token:       ", cfg.Token)
	fmt.Println("  Data folder: ", dir)
	fmt.Println("Keep this window open. Press Ctrl+C to quit.")
	if !*noBrowser {
		go openBrowser(ui)
	}
	log.Fatal(http.Serve(ln, mux))
}

func openBrowser(url string) {
	time.Sleep(300 * time.Millisecond)
	var cmd *exec.Cmd
	switch runtime.GOOS {
	case "windows":
		cmd = exec.Command("rundll32", "url.dll,FileProtocolHandler", url)
	case "darwin":
		cmd = exec.Command("open", url)
	default:
		cmd = exec.Command("xdg-open", url)
	}
	cmd.Start()
}
