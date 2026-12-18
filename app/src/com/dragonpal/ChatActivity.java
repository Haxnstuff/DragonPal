package com.dragonpal;

import android.app.Activity;
import android.content.Intent;
import android.os.Bundle;
import android.speech.tts.TextToSpeech;
import android.view.inputmethod.InputMethodManager;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ListView;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;
import java.util.Locale;

/** Chat interface + share target (ACTION_SEND text goes straight to the dragon). */
public class ChatActivity extends Activity {

    private MemoryStore mem;
    private ListView list;
    private EditText input;
    private Button send;
    private TextView header;
    private final List<String> lines = new ArrayList<>();
    private ArrayAdapter<String> adapter;
    private final List<AiClient.Msg> session = new ArrayList<>();
    private TextToSpeech tts;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        setContentView(R.layout.activity_chat);
        mem = new MemoryStore(this);
        list = findViewById(R.id.list);
        input = findViewById(R.id.input);
        send = findViewById(R.id.send);
        header = findViewById(R.id.chat_header);

        adapter = new ArrayAdapter<>(this, android.R.layout.simple_list_item_1, lines);
        list.setAdapter(adapter);
        updateHeader();

        tts = new TextToSpeech(this, s -> {
            if (s == TextToSpeech.SUCCESS) tts.setLanguage(Locale.US);
        });

        send.setOnClickListener(v -> {
            String text = input.getText().toString().trim();
            if (text.isEmpty()) return;
            input.setText("");
            hideKeyboard();
            onUserMessage(text);
        });

        if (b == null) {
            handleShareIntent(getIntent());
        }
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
        handleShareIntent(intent);
    }

    private void handleShareIntent(Intent intent) {
        if (Intent_.isShare(intent)) {
            String shared = Intent_.sharedText(intent);
            intent.removeExtra(Intent.EXTRA_TEXT);
            intent.setAction(Intent.ACTION_MAIN);
            setIntent(intent);
            if (shared != null) {
                String trimmed = shared.trim();
                if (!trimmed.isEmpty()) onUserMessage(trimmed);
            }
        }
    }

    private void updateHeader() {
        header.setText(mem.dragonName() + ("grumpy".equals(mem.mood()) ? " (grumpy)" : ""));
    }

    private void onUserMessage(String text) {
        add("You: " + text);
        ModelCatalog.Preset p = ModelCatalog.byId(mem.providerId());
        String base = mem.baseUrl();
        if (base.isEmpty() || (p.requiresKey && mem.apiKey().isEmpty() && !ModelCatalog.isLocalUrl(base))) {
            add(mem.dragonName() + ": Configure your provider / API key in Dragon Pal settings first!");
            return;
        }

        if (DragonPersona.isDragonThreat(text)) {
            mem.setMood("grumpy");
            updateHeader();
        } else if (DragonPersona.isApology(text) && "grumpy".equals(mem.mood())) {
            mem.setMood("happy");
            updateHeader();
        }
        mem.remember("user", text);

        AiClient.Msg u = new AiClient.Msg();
        u.role = "user";
        u.content = text;
        session.add(u);
        if (session.size() > 20) session.remove(0);

        add(mem.dragonName() + " is thinking...");
        final int thinkingIdx = lines.size() - 1;
        List<AiClient.Msg> snapshot = new ArrayList<>(session);

        AiClient.chat(mem, snapshot, null, new AiClient.Callback() {
            @Override public void onResult(String t) {
                runOnUiThread(() -> {
                    if (isFinishing() || isDestroyed()) return;
                    mem.remember("assistant", t);
                    AiClient.Msg a = new AiClient.Msg();
                    a.role = "assistant";
                    a.content = t;
                    session.add(a);
                    if (session.size() > 20) session.remove(0);
                    if (thinkingIdx >= 0 && thinkingIdx < lines.size()) {
                        lines.set(thinkingIdx, mem.dragonName() + ": " + t);
                    } else {
                        lines.add(mem.dragonName() + ": " + t);
                    }
                    adapter.notifyDataSetChanged();
                    speak(t);
                });
            }

            @Override public void onError(String e) {
                runOnUiThread(() -> {
                    if (isFinishing() || isDestroyed()) return;
                    String msg = mem.dragonName() + ": (error: " + e + ")";
                    if (thinkingIdx >= 0 && thinkingIdx < lines.size()) {
                        lines.set(thinkingIdx, msg);
                    } else {
                        lines.add(msg);
                    }
                    adapter.notifyDataSetChanged();
                });
            }
        });
    }

    private void add(String s) {
        lines.add(s);
        adapter.notifyDataSetChanged();
        list.setSelection(lines.size() - 1);
    }

    private void speak(String text) {
        if (tts != null && text != null && !text.isEmpty() && mem.ttsEnabled()) {
            tts.speak(text, TextToSpeech.QUEUE_ADD, null, "dragon");
        }
    }

    private void hideKeyboard() {
        InputMethodManager imm = (InputMethodManager) getSystemService(INPUT_METHOD_SERVICE);
        if (imm != null) imm.hideSoftInputFromWindow(input.getWindowToken(), 0);
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        if (tts != null) { tts.stop(); tts.shutdown(); }
    }

    private static final class Intent_ {
        static boolean isShare(Intent i) {
            return i != null && Intent.ACTION_SEND.equals(i.getAction());
        }
        static String sharedText(Intent i) {
            if (i == null) return null;
            CharSequence cs = i.getCharSequenceExtra(Intent.EXTRA_TEXT);
            return cs != null ? cs.toString() : i.getStringExtra(Intent.EXTRA_TEXT);
        }
    }
}
