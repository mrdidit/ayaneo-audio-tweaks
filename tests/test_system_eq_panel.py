"""Run the actual EQ panel callbacks on a host JVM with deterministic Android fakes.

The fakes supply view state/event delivery only. Root calls are queued observations;
no Android service, native helper, root command or device is executed.
"""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / 'app/src/main/java/dev/dmgaudio/fix/SystemEqPanel.java'
# The panel reads the backend's answers through the app's real parseStatus, not a copy of it.
_ACTIVITY = (Path(__file__).resolve().parents[1] / 'app/src/main/java/dev/dmgaudio/fix/MainActivity.java').read_text()
REAL_PARSE_STATUS = ('package dev.dmgaudio.fix; import java.util.*; public class MainActivity {\n'
                     + '    static Map<String, String> parseStatus(String output) {'
                     + _ACTIVITY.split('    static Map<String, String> parseStatus(String output) {', 1)[1].split('\n    }\n', 1)[0]
                     + '\n    }\n}\n')

STUBS = {
'android/R.java': 'package android; public class R { public static class attr { public static final int state_checked=1; }}',
'android/graphics/Color.java': 'package android.graphics; public class Color { public static int rgb(int a,int b,int c){return 0;} }',
'android/graphics/Typeface.java': 'package android.graphics; public class Typeface { public static final int BOLD=1; }',
'android/content/res/ColorStateList.java': 'package android.content.res; public class ColorStateList { public ColorStateList(int[][] a,int[] b){} public static ColorStateList valueOf(int x){return new ColorStateList(null,null);} }',
'android/content/res/Resources.java': 'package android.content.res; public class Resources { public static class Metrics { public float density=1; } public Metrics getDisplayMetrics(){return new Metrics();} }',
'android/content/SharedPreferences.java': r"""package android.content; import java.util.*; public class SharedPreferences {
 private final Map<String,Object> values=new HashMap<>();
 public int getInt(String k,int d){return values.containsKey(k)?(Integer)values.get(k):d;}
 public long getLong(String k,long d){return values.containsKey(k)?(Long)values.get(k):d;}
 public boolean getBoolean(String k,boolean d){return values.containsKey(k)?(Boolean)values.get(k):d;}
 public boolean contains(String k){return values.containsKey(k);}
 public String getString(String k,String d){return values.containsKey(k)?(String)values.get(k):d;}
 public Editor edit(){return new Editor();} public class Editor {
  public Editor putInt(String k,int v){values.put(k,v);return this;} public Editor putString(String k,String v){values.put(k,v);return this;} public Editor putBoolean(String k,boolean v){values.put(k,v);return this;} public Editor putLong(String k,long v){values.put(k,v);return this;} public void apply(){} }
}""",
'android/app/Activity.java': r"""package android.app; import java.util.*; import java.util.concurrent.*; import android.content.*;
 public class Activity { private final Map<String,SharedPreferences> prefs=new HashMap<>(); private final Queue<Runnable> tasks=new ConcurrentLinkedQueue<>();
 public SharedPreferences getSharedPreferences(String n,int mode){return prefs.computeIfAbsent(n,k->new SharedPreferences());}
 public void runOnUiThread(Runnable r){tasks.add(r);} public void flush(){Runnable r;while((r=tasks.poll())!=null)r.run();}
 public boolean isFinishing(){return false;} public boolean isDestroyed(){return false;} }
""",
'android/os/SystemClock.java': 'package android.os; public class SystemClock { public static long now; public static long uptimeMillis(){return now;} public static long elapsedRealtime(){return 600_000L+now;} }',
'android/os/Looper.java': 'package android.os; public class Looper { public static Looper getMainLooper(){return new Looper();} }',
'android/os/Handler.java': r"""package android.os; import java.util.*; public class Handler {
 private final List<Runnable> tasks=new ArrayList<>(); public Handler(Looper l){}
 public boolean post(Runnable r){tasks.add(r);return true;} public long lastDelay=-1; public boolean postDelayed(Runnable r,long n){lastDelay=n;return post(r);}
 public void removeCallbacks(Runnable r){tasks.removeIf(x->x==r);} public void removeCallbacksAndMessages(Object x){tasks.clear();}
 public int count(){return tasks.size();} public void fire(){List<Runnable> copy=new ArrayList<>(tasks);tasks.clear();for(Runnable r:copy)r.run();}}
""",
'android/view/Gravity.java': 'package android.view; public class Gravity { public static final int CENTER_VERTICAL=1,END=2,CENTER=3,CENTER_HORIZONTAL=4; }',
'android/view/View.java': r"""package android.view; import android.content.res.*; public class View {
 public static final int ACCESSIBILITY_LIVE_REGION_POLITE=1,VISIBLE=0,GONE=8; private int visibility; public void setVisibility(int x){visibility=x;} public int getVisibility(){return visibility;}
 public void setBackground(Object x){} public void setPadding(int l,int t,int r,int b){} private static int serial; private int id; private boolean enabled=true; private OnClickListener click;
 public interface OnClickListener {void onClick(View v);} public static int generateViewId(){return ++serial;} public void setId(int x){id=x;} public int getId(){return id;}
 private boolean selected; public void setSelected(boolean x){selected=x;} public boolean isSelected(){return selected;}
 public void setEnabled(boolean e){enabled=e;} public boolean isEnabled(){return enabled;} public void setOnClickListener(OnClickListener c){click=c;}
 public void performClick(){if(enabled&&click!=null)click.onClick(this);} public void setMinimumHeight(int x){} public void setMinHeight(int x){} public void setContentDescription(String x){} public void setAccessibilityLiveRegion(int x){}
 public Resources getResources(){return new Resources();} }
""",
'android/widget/LinearLayout.java': r"""package android.widget; import android.view.*; import android.app.*; public class LinearLayout extends View {
 public static final int VERTICAL=1,HORIZONTAL=0; public LinearLayout(Activity a){} public void setOrientation(int x){} public void setGravity(int x){} public final java.util.List<View> children=new java.util.ArrayList<>(); public void addView(View v){children.add(v);} public void addView(View v,LayoutParams p){children.add(v);} public void removeAllViews(){children.clear();} public void removeView(View v){children.remove(v);} public int indexOfChild(View v){return children.indexOf(v);} public void addView(View v,int at,LayoutParams p){children.add(at,v);}
 public static class LayoutParams { public int topMargin; public LayoutParams(int a,int b){} public LayoutParams(int a,int b,float c){} public void setMarginStart(int x){} }}
""",
'android/widget/TextView.java': r"""package android.widget; import android.app.*; import android.view.*; public class TextView extends View {
 private String text=""; public TextView(Activity a){} public void setText(String x){text=x;} public String getText(){return text;} public void setTextColor(int x){} public void setTextSize(int x){} public void setTypeface(Object x,int y){} public void setGravity(int x){} }
""",
'android/widget/Button.java': 'package android.widget; import android.app.*; import android.content.res.*; public class Button extends TextView { public Button(Activity a){super(a);} public void setAllCaps(boolean x){} public void setBackgroundTintList(ColorStateList c){} }',
'android/widget/CompoundButton.java': r"""package android.widget; import android.app.*; public class CompoundButton extends Button {
 private boolean checked; private OnCheckedChangeListener listener; public RadioGroup group;
 public interface OnCheckedChangeListener {void onCheckedChanged(CompoundButton b,boolean c);} public CompoundButton(Activity a){super(a);}
 public void setChecked(boolean c){if(checked==c)return;checked=c;if(group!=null)group.child(this,c);if(listener!=null)listener.onCheckedChanged(this,c);}
 public boolean isChecked(){return checked;} public void setOnCheckedChangeListener(OnCheckedChangeListener l){listener=l;} }
""",
'android/widget/Switch.java': 'package android.widget; import android.app.*; import android.content.res.*; public class Switch extends CompoundButton { public Switch(Activity a){super(a);} public void setThumbTintList(ColorStateList c){} }',
'android/widget/RadioButton.java': 'package android.widget; import android.app.*; import android.content.res.*; public class RadioButton extends CompoundButton { public RadioButton(Activity a){super(a);} public void setButtonTintList(ColorStateList c){} }',
'android/widget/RadioGroup.java': r"""package android.widget; import android.app.*; import android.view.*; import java.util.*; public class RadioGroup extends LinearLayout {
 private final List<CompoundButton> buttons=new ArrayList<>(); private boolean updating; private OnCheckedChangeListener listener;
 public interface OnCheckedChangeListener {void onCheckedChanged(RadioGroup g,int id);} public RadioGroup(Activity a){super(a);}
 public void addView(View v,LinearLayout.LayoutParams p){CompoundButton b=(CompoundButton)v;b.group=this;buttons.add(b);}
 public void check(int id){for(CompoundButton b:buttons)if(b.getId()==id)b.setChecked(true);}
 public void child(CompoundButton b,boolean checked){if(updating||!checked)return;updating=true;for(CompoundButton other:buttons)if(other!=b)other.setChecked(false);updating=false;if(listener!=null)listener.onCheckedChanged(this,b.getId());}
 public void setOnCheckedChangeListener(OnCheckedChangeListener l){listener=l;} }
""",
'android/widget/SeekBar.java': r"""package android.widget; import android.app.*; import android.view.*; import android.content.res.*; public class SeekBar extends View {
 private int progress,max; private OnSeekBarChangeListener listener;
 public interface OnSeekBarChangeListener {void onProgressChanged(SeekBar v,int p,boolean u);void onStartTrackingTouch(SeekBar v);void onStopTrackingTouch(SeekBar v);}
 public SeekBar(Activity a){} public void setMax(int n){max=n;} public void setProgress(int p){progress=Math.max(0,Math.min(max,p));if(listener!=null)listener.onProgressChanged(this,progress,false);}
 public int getProgress(){return progress;} public void setOnSeekBarChangeListener(OnSeekBarChangeListener l){listener=l;}
 public void user(int p){if(!isEnabled())return;progress=Math.max(0,Math.min(max,p));if(listener!=null)listener.onProgressChanged(this,progress,true);}
 public void begin(){if(isEnabled()&&listener!=null)listener.onStartTrackingTouch(this);} public void end(){if(listener!=null)listener.onStopTrackingTouch(this);}
 public void setProgressTintList(ColorStateList c){} public void setThumbTintList(ColorStateList c){} }
""",
# The panel's look comes from these classes; the fakes keep only the widgets and state.
'dev/dmgaudio/fix/Ui.java': r"""package dev.dmgaudio.fix; import android.app.*; import android.view.*; import android.widget.*;
 final class Ui { static final int TEXT=1,MUTED=2,FAINT=3,ACCENT=4,WARNING=5,IDLE=6,SURFACE_HIGH=7,BUTTON_TONAL=1,BUTTON_PRIMARY=2;
 static final class PixelBox { PixelBox(Activity a,int fill,int stroke,int width,int shadow,boolean pressed){} }
 static LinearLayout card(Activity a){return new LinearLayout(a);} static LinearLayout row(Activity a){return new LinearLayout(a);} static LinearLayout column(Activity a){return new LinearLayout(a);}
 static TextView label(Activity a,String t,int size,int color){TextView v=new TextView(a);v.setText(t);return v;} static TextView caption(Activity a,String t){return label(a,t,0,0);}
 static Switch toggle(Activity a,String t){Switch v=new Switch(a);v.setText(t);return v;} static Button button(Activity a,String t,int style){Button v=new Button(a);v.setText(t);return v;}
 static Button chip(Activity a,String t){return button(a,t,0);} static SeekBar slider(Activity a,int max,boolean bipolar){SeekBar v=new SeekBar(a);v.setMax(max);return v;}
 static RadioButton segment(Activity a,String t){RadioButton v=new RadioButton(a);v.setId(View.generateViewId());v.setText(t);return v;} static RadioGroup segments(Activity a){return new RadioGroup(a);}
 static void addSegment(RadioGroup g,RadioButton b){g.addView(b,new LinearLayout.LayoutParams(0,0));} static View dot(Activity a,int c){return new View();} static void tintDot(View v,int c){}
 static LinearLayout flow(Activity a){return new LinearLayout(a);} static void add(LinearLayout p,View c,int top){p.addView(c);} }
""",
# The explanations shown for Y are text only; the panel just registers them.
'dev/dmgaudio/fix/Help.java': 'package dev.dmgaudio.fix; import android.view.*; final class Help { static int count; static void set(View v,String title,String text){ if(v==null||title.isEmpty()||text.isEmpty())throw new AssertionError("empty explanation"); count++; } }',
# Spectrum bars are a removable module: the fake leaves the bank as it is.
'dev/dmgaudio/fix/SpectrumView.java': r"""package dev.dmgaudio.fix; import android.app.*; import android.view.*; import android.widget.*; import android.content.*;
 final class SpectrumView extends View { static final boolean FEATURE=false; SpectrumView(Activity a){} void setCurve(int[] g){}
 static View behind(Activity a,SpectrumView s,View bank,int h,int t,int b,boolean f){return bank;} static void addSetting(Activity a,LinearLayout p,SharedPreferences s,SpectrumView v){} }
""",
'dev/dmgaudio/fix/BandSlider.java': 'package dev.dmgaudio.fix; import android.app.*; import android.widget.*; final class BandSlider extends SeekBar { BandSlider(Activity a){super(a);} }',
'dev/dmgaudio/fix/EqCurveView.java': r"""package dev.dmgaudio.fix; import android.app.*; import android.view.*; final class EqCurveView extends View {
 int[] gains; float preamp; boolean active,usable; EqCurveView(Activity a){} void setCurve(int[] g,float p,boolean on,boolean u){gains=g.clone();preamp=p;active=on;usable=u;} }
""",
'dev/dmgaudio/fix/RootClient.java': r"""package dev.dmgaudio.fix; import java.util.*; import java.util.concurrent.*;
 public class RootClient {
 public static class Result { public final int exitCode;public final String output;public final boolean timedOut;public Result(int c,String o,boolean t){exitCode=c;output=o;timedOut=t;} }
 public static class Call { public final boolean inspect,enabled;public final String mode;public final int preamp;public final int[] gains;
 public String[] modes;public int[] preamps;public int[][] paths;
 Call(boolean i,boolean e,String m,int p,int[] g){inspect=i;enabled=e;mode=m;preamp=p;gains=g==null?null:g.clone();}}
 public final List<Call> calls=Collections.synchronizedList(new ArrayList<>());public final BlockingQueue<Result> replies=new LinkedBlockingQueue<>();
 public Result inspectSystemEq(){calls.add(new Call(true,false,null,0,null));return take();}
 public Result setSystemEqV2(boolean e,String m,int p,int[] g){calls.add(new Call(false,e,m,p,g));return take();}
 public Result setSystemEqV3(boolean e,String[] m,int[] p,int[][] g){Call c=new Call(false,e,null,0,null);c.modes=m.clone();c.preamps=p.clone();c.paths=new int[][]{g[0].clone(),g[1].clone(),g[2].clone()};calls.add(c);return take();}
 private Result take(){try{return replies.poll(4,TimeUnit.SECONDS);}catch(Exception x){throw new RuntimeException(x);}}
 }
""",
'dev/dmgaudio/fix/MainActivity.java': REAL_PARSE_STATUS,
}

HARNESS = r"""package dev.dmgaudio.fix;
import android.app.*; import android.os.*; import android.widget.*; import java.lang.reflect.*; import java.util.*;
public class PanelHarness {
 static void check(boolean ok,String why){if(!ok)throw new AssertionError(why);}
 @SuppressWarnings("unchecked") static <T>T field(Object o,String n)throws Exception{Field f=o.getClass().getDeclaredField(n);f.setAccessible(true);return (T)f.get(o);}
 static String text(SystemEqPanel p,String n)throws Exception{return ((TextView)field(p,n)).getText();}
 static String csv(int[] a){StringJoiner j=new StringJoiner(",");for(int n:a)j.add(""+n);return j.toString();}
 static RootClient.Result result(String layout,int enabled,String mode,int preamp,int[] gains,int required,int waiting,boolean fail){
  return new RootClient.Result(fail?1:0,"eq_supported=1\neq_layout="+layout+"\neq_enabled="+enabled+"\neq_headroom_mode="+mode+"\neq_preamp_half_db="+preamp+"\neq_gains="+csv(gains)+"\neq_restore_required="+required+"\neq_restore_waiting="+waiting+"\neq_restore_pending_count="+(required>0?1:0)+"\neq_modified_count="+(enabled>0?1:0)+"\neq_status=checked\neq_paths=ull1\nsuccess="+(fail?0:1)+"\nerror="+(fail?"set_or_readback_failed":"none")+"\n",false);
 }
 static RootClient.Result pathsResult(int enabled,int[] p,int[] u,int[] m){
  String specs="eq_gains_primary="+csv(p)+"\neq_headroom_mode_primary=auto\neq_preamp_half_db_primary=0\neq_gains_ull="+csv(u)+"\neq_headroom_mode_ull=auto\neq_preamp_half_db_ull=0\neq_gains_media="+csv(m)+"\neq_headroom_mode_media="+(m[9]==2?"manual":"auto")+"\neq_preamp_half_db_media="+(m[9]==2?-8:0)+"\n";
  return new RootClient.Result(0,"eq_supported=1\neq_layout=ten_paths\neq_enabled="+enabled+"\neq_headroom_mode=auto\neq_preamp_half_db=0\neq_gains="+csv(p)+"\n"+specs+"eq_restore_required=0\neq_restore_waiting=0\neq_restore_pending_count=0\neq_modified_count="+enabled+"\neq_status=checked\neq_paths=ull1\nsuccess=1\nerror=none\n",false);
 }
 static RootClient.Result operationBusy(){return new RootClient.Result(1,"operation_busy=1\nsuccess=0\nerror=operation_busy\nerror=A later wrapper error\n",false);}
 // The fixtures stand for an install that has its preamp choice looked at and Delay EQ writes at Off,
 // as every install had up to 0.8.0; a fresh one (fresh=true) is checked in freshInstallDefaults.
 static boolean fresh;
 static Activity prepared(Activity a){
  if(!fresh)a.getSharedPreferences(EqPrefs.FILE,0).edit().putBoolean(SystemEqPanel.PEAK_DEFAULT_DONE,true).putInt(EqPrefs.WRITE_DELAY,0).apply();
  return a;
 }
 static class Fixture implements AutoCloseable {
  Activity a=prepared(new Activity());RootClient r=new RootClient();SystemEqPanel p=new SystemEqPanel(a,r,(x,y)->{});Handler h;SeekBar[] s;
  Fixture()throws Exception{h=field(p,"handler");s=field(p,"sliders");}
  void initial(String layout,String mode,int preamp,int[] gains)throws Exception{r.replies.add(result(layout,1,mode,preamp,gains,0,0,false));p.refresh();settle();}
  void calls(int n)throws Exception{long end=System.nanoTime()+2_000_000_000L;while(r.calls.size()<n&&System.nanoTime()<end){a.flush();Thread.sleep(1);}check(r.calls.size()==n,"call count "+n+" actual "+r.calls.size());}
  void settle()throws Exception{long end=System.nanoTime()+2_000_000_000L;while((Boolean)field(p,"busy")&&System.nanoTime()<end){a.flush();Thread.sleep(1);}a.flush();check(!(Boolean)field(p,"busy"),"still busy");}
  public void close(){p.dispose();}
 }
 static void freshInstallDefaults()throws Exception{
  fresh=true;
  try{freshInstall();}finally{fresh=false;}
 }
 static void freshInstall()throws Exception{
  int[] flat=new int[10];
  // Delay EQ writes starts at 2 seconds; the slider's Off is still the short delay.
  try(Fixture f=new Fixture()){
   check(text(f.p,"writeDelayValue").equals("2 s"),"delay shows 2 s");
   check(!f.a.getSharedPreferences(EqPrefs.FILE,0).contains(EqPrefs.WRITE_DELAY),"nothing stored for a default");
   f.initial("ten","auto",0,flat);f.s[0].user(14);check(f.h.lastDelay==2000,"fader waits 2 s "+f.h.lastDelay);
   ((SeekBar)field(f.p,"writeDelay")).user(0);f.s[0].user(15);check(f.h.lastDelay==350,"Off is the short delay");
   // Nothing is left waiting when the page closes: the other checks count writes.
   f.h.fire();f.calls(2);f.r.replies.add(result("ten",1,"auto",0,flat,0,0,false));f.settle();
  }
  // Never set: EQ off, flat, the backend's Auto. The page shows Curve peak, once.
  try(Fixture f=new Fixture()){
   f.r.replies.add(result("ten",0,"auto",0,flat,0,0,false));f.p.refresh();f.settle();
   check(((RadioButton)field(f.p,"peakHeadroom")).isChecked(),"a never-set EQ starts on Curve peak");
   check(f.a.getSharedPreferences(EqPrefs.FILE,0).getBoolean(SystemEqPanel.PEAK_DEFAULT_DONE,false),"looked at once");
   check(f.r.calls.size()==1,"the default writes nothing");
  }
  // An EQ somebody set keeps its Auto: switched on, or a curve, or a manual level.
  int[] bass={2,2,0,0,0,0,0,0,0,0};
  for(int kind=0;kind<3;kind++)try(Fixture f=new Fixture()){
   f.r.replies.add(kind==0?result("ten",1,"auto",0,flat,0,0,false):kind==1?result("ten",0,"auto",0,bass,0,0,false):result("ten",0,"manual",-4,flat,0,0,false));
   f.p.refresh();f.settle();
   check(!((RadioButton)field(f.p,"peakHeadroom")).isChecked(),"a set EQ keeps its preamp choice "+kind);
  }
  // Auto chosen later on a flat curve stays: the look happens once.
  try(Fixture f=new Fixture()){
   f.a.getSharedPreferences(EqPrefs.FILE,0).edit().putBoolean(SystemEqPanel.PEAK_DEFAULT_DONE,true).apply();
   f.r.replies.add(result("ten",0,"auto",0,flat,0,0,false));f.p.refresh();f.settle();
   check(!((RadioButton)field(f.p,"peakHeadroom")).isChecked(),"a later Auto stays");
  }
 }
 // Seen on a Pocket DMG (2026-12-14): the app was opened seven seconds before Android reported the end
 // of start-up. The page read the EQ as off, said "Off · No app EQ requested" and never read again,
 // although the EQ came back on a moment later.
 static void openedBeforeTheSwitchBackAfterRestart()throws Exception{
  int[] bass={2,2,0,0,0,0,0,0,0,0};
  long clock=android.os.SystemClock.now;
  try{
   android.os.SystemClock.now=-590_000; // ten seconds after the start
   try(Fixture f=new Fixture()){
    android.content.SharedPreferences prefs=f.a.getSharedPreferences(EqPrefs.FILE,0);
    prefs.edit().putBoolean(EqPrefs.ON_INTENT,true).apply();
    f.r.replies.add(result("ten",0,"auto",0,bass,0,0,false));f.p.refresh();f.settle();
    check(text(f.p,"state").equals(SystemEqPanel.COMING_BACK),"says it is coming back: "+text(f.p,"state"));
    check(!((Switch)field(f.p,"enabled")).isChecked(),"still off");
    // The switch-back ends: the open page reads again by itself and shows the EQ on.
    prefs.edit().putString(EqPrefs.LAST_BOOT,EqPrefs.bootId()).putString(EqPrefs.LAST_OUTCOME,"applied").putLong(EqPrefs.LAST_TIME,System.currentTimeMillis()).apply();
    f.r.replies.add(result("ten",1,"auto",0,bass,0,0,false));
    SystemEqPanel.bootRestoreEnded();f.settle();
    check(f.r.calls.size()==2&&f.r.calls.get(1).inspect,"one more read, no write");
    check(((Switch)field(f.p,"enabled")).isChecked(),"switch shows on");
    check(text(f.p,"state").startsWith("On"),"state shows on: "+text(f.p,"state"));
    // A page built afterwards (leaving and re-entering the app) does not show the kept "off" answer.
    check(!f.p.restoreLast()||text(f.p,"state").startsWith("On"),"no stale answer");
   }
   // A read of the page's own that is still running is waited out, then the page reads again.
   try(Fixture f=new Fixture()){
    android.content.SharedPreferences prefs=f.a.getSharedPreferences(EqPrefs.FILE,0);
    prefs.edit().putBoolean(EqPrefs.ON_INTENT,true).apply();
    f.p.refresh();f.calls(1);
    SystemEqPanel.bootRestoreEnded();
    check(f.h.lastDelay==1000,"waits for the running read");
    f.r.replies.add(result("ten",0,"auto",0,bass,0,0,false));f.settle();
    prefs.edit().putString(EqPrefs.LAST_BOOT,EqPrefs.bootId()).putString(EqPrefs.LAST_OUTCOME,"applied").apply();
    f.r.replies.add(result("ten",1,"auto",0,bass,0,0,false));
    f.h.fire();f.calls(2);f.settle();
    check(((Switch)field(f.p,"enabled")).isChecked(),"shows on after the wait");
   }
   // Not left on, or its restore switched off: plain off, as before.
   for(int kind=0;kind<2;kind++)try(Fixture f=new Fixture()){
    android.content.SharedPreferences.Editor e=f.a.getSharedPreferences(EqPrefs.FILE,0).edit();
    if(kind==0)e.putBoolean(EqPrefs.ON_INTENT,false);else e.putBoolean(EqPrefs.ON_INTENT,true).putBoolean(EqPrefs.RESTORE_ON_BOOT,false);
    e.apply();
    f.r.replies.add(result("ten",0,"auto",0,bass,0,0,false));f.p.refresh();f.settle();
    check(text(f.p,"state").equals("Off · No app EQ requested"),"plain off "+kind+": "+text(f.p,"state"));
   }
   // Long after the start with no switch-back: never "coming back".
   android.os.SystemClock.now=0;
   try(Fixture f=new Fixture()){
    f.a.getSharedPreferences(EqPrefs.FILE,0).edit().putBoolean(EqPrefs.ON_INTENT,true).apply();
    f.r.replies.add(result("ten",0,"auto",0,bass,0,0,false));f.p.refresh();f.settle();
    check(!text(f.p,"state").equals(SystemEqPanel.COMING_BACK),"not coming back after two minutes");
   }
   check(EqPrefs.comingBack(true,true,false,119_999)&&!EqPrefs.comingBack(true,true,false,120_000)&&!EqPrefs.comingBack(true,true,true,5_000)
     &&!EqPrefs.comingBack(false,true,false,5_000)&&!EqPrefs.comingBack(true,false,false,5_000),"coming back only while it can still come");
  }finally{android.os.SystemClock.now=clock;}
 }
 static void ownPresetsComeFirst()throws Exception{
  try(Fixture f=new Fixture()){
   LinearLayout parent=field(f.p,"presetParent"),own=field(f.p,"customRow"),builtIn=field(f.p,"builtInRow");
   check(parent.indexOfChild(builtIn)>=0&&parent.indexOfChild(builtIn)<parent.indexOfChild(own),"no own preset: built-in row first");
   int before=parent.children.size();
   check(f.p.saveCustom("Mine"),"saved");
   check(parent.indexOfChild(own)<parent.indexOfChild(builtIn)&&parent.indexOfChild(builtIn)==parent.indexOfChild(own)+1,"own presets first once there is one");
   check(parent.children.size()==before,"nothing added or lost");
   f.p.deleteCustom(0);
   check(parent.indexOfChild(builtIn)<parent.indexOfChild(own),"back when the last one is deleted");
  }
 }
 public static void main(String[] args)throws Exception{
  freshInstallDefaults();ownPresetsComeFirst();openedBeforeTheSwitchBackAfterRestart();
  try(Fixture f=new Fixture()){
   check(f.r.calls.isEmpty(),"constructor must not call root");f.initial("legacy5","auto",0,new int[]{4,4,-2,-2,-2});
   check(f.r.calls.get(0).inspect,"opening only inspect");check(((Switch)field(f.p,"enabled")).isChecked(),"legacy stays enabled");
   for(SeekBar s:f.s)check(s.getProgress()==12,"legacy frequencies must not migrate");
   check(text(f.p,"state").contains("Previous five-band"),"legacy state label");check(text(f.p,"headroom").contains("earlier EQ is retained"),"legacy headroom label");check(f.h.count()==0,"reflect cannot queue SET");
  }
  int[] stored={12,-12,1,-1,2,-2,3,-3,0,4};
  try(Fixture f=new Fixture()){
   f.initial("ten","manual",-7,stored);check(((RadioButton)field(f.p,"manualHeadroom")).isChecked(),"root Manual restore");
   check(((SeekBar)field(f.p,"manualPreamp")).getProgress()==41,"root preamp restore");for(int i=0;i<10;i++)check(f.s[i].getProgress()==stored[i]+12,"root band restore");
   check(text(f.p,"headroom").equals("Manual preamp: −3.5 dB"),"manual label exact");check(f.h.count()==0,"root state reflection cannot apply");
   ((Button)field(f.p,"reset")).performClick();for(SeekBar s:f.s)check(s.getProgress()==12,"reset every band");
   check(((SeekBar)field(f.p,"manualPreamp")).getProgress()==48,"reset preamp");check(((RadioButton)field(f.p,"manualHeadroom")).isChecked(),"reset preserves Manual");
   f.r.replies.add(result("ten",1,"manual",0,new int[10],0,0,false));f.h.fire();f.calls(2);f.settle();
   RootClient.Call c=f.r.calls.get(1);check(c.mode.equals("manual")&&c.preamp==0&&Arrays.equals(c.gains,new int[10]),"reset exact native intent");
  }
  try(Fixture f=new Fixture()){
   f.initial("ten","manual",0,new int[10]);f.s[0].begin();f.s[0].user(24);check(f.h.count()==0,"no submit while dragging");
   check(text(f.p,"headroom").equals("Manual preamp: 0 dB"),"boost cannot secretly attenuate Manual");check(text(f.p,"headroomNote").contains("may clip"),"manual boost warning");
   f.s[0].end();f.h.fire();f.calls(2);RootClient.Call c=f.r.calls.get(1);check(c.mode.equals("manual")&&c.preamp==0&&c.gains[0]==12,"manual unattenuated request");
   f.s[0].begin();f.s[0].user(15);f.s[0].user(17);f.s[0].end();f.h.fire();check(f.r.calls.size()==2,"busy coalesces");
   int[] first=new int[10];first[0]=12;f.r.replies.add(result("ten",1,"manual",0,first,0,0,false));f.settle();check(f.s[0].getProgress()==17,"old reply cannot overwrite draft");
   f.h.fire();f.calls(3);check(f.r.calls.get(2).gains[0]==5,"latest revision submitted");int[] last=new int[10];last[0]=5;f.r.replies.add(result("ten",1,"manual",0,last,0,0,false));f.settle();check(f.h.count()==0,"no duplicate followup");
  }
  try(Fixture f=new Fixture()){
   f.initial("ten","manual",-7,new int[10]);f.s[0].user(15);f.h.fire();f.calls(2);
   f.s[0].begin();f.s[0].user(19);f.s[0].end();f.h.fire();
   f.r.replies.add(result("ten",0,"manual",-7,new int[10],1,0,true));f.settle();check(f.h.count()==0&&!(Boolean)field(f.p,"pending"),"failure cancels latest pending");
   check(f.s[0].getProgress()==19,"failure retains draft");check(!f.s[0].isEnabled(),"failure disables band edits");f.s[0].end();check(f.h.count()==0,"late release cannot retry");
   check(text(f.p,"restore").equals("Restore filters")&&((android.view.View)field(f.p,"restoreRow")).getVisibility()==android.view.View.VISIBLE,"explicit recovery action, shown under the switch");
   check(text(f.p,"reset").equals("Reset flat")&&!((Button)field(f.p,"reset")).isEnabled(),"Reset flat keeps its name and waits for the restore");
   check("Speaker EQ needs restoring".equals(f.p.attention()),"the Overview page and the menu are told");
   ((Button)field(f.p,"reset")).performClick();check(f.r.calls.size()==2,"Reset flat does nothing meanwhile");
   ((Button)field(f.p,"restore")).performClick();f.h.fire();f.calls(3);
   RootClient.Call c=f.r.calls.get(2);check(!c.enabled&&c.mode.equals("manual")&&c.preamp==-7&&c.gains[0]==7,"restore retains draft and is OFF");
   int[] draft=new int[10];draft[0]=7;f.r.replies.add(result("ten",0,"manual",-7,draft,0,0,false));f.settle();
  }
  try(Fixture f=new Fixture()){
   int[] bad=new int[10];bad[9]=13;f.initial("ten","manual",-7,bad);for(SeekBar s:f.s)check(s.getProgress()==12,"malformed root state cannot partially reflect");check((Boolean)field(f.p,"initialRead"),"invalid root read remains pending");
   f.r.replies.add(result("ten",1,"manual",-7,stored,0,0,false));f.p.refresh();f.settle();check(!(Boolean)field(f.p,"initialRead"),"valid later read completes");check(f.s[9].getProgress()==16,"valid later root state applied");check(f.r.calls.size()==2&&f.r.calls.get(1).inspect&&f.h.count()==0,"refresh never SET");
  }
  try(Fixture f=new Fixture()){
   f.r.replies.add(result("ten",0,"auto",0,new int[10],1,1,false));f.p.refresh();f.settle();check(text(f.p,"state").contains("paused playback resumes"),"pending restore never complete");check(f.h.count()==0&&f.r.calls.size()==1,"pending inspect cannot auto SET");
  }
  try(Fixture f=new Fixture()){
   f.r.replies.add(operationBusy());f.p.refresh();f.settle();
   check(!(Boolean)field(f.p,"restoreRequired")&&!(Boolean)field(f.p,"restoreWaiting"),"initial busy is not DSP damage");
   check(!((Switch)field(f.p,"enabled")).isChecked()&&!f.s[0].isEnabled(),"initial busy cannot invent support or enable state");
   check(((Button)field(f.p,"refresh")).isEnabled()&&f.h.count()==0,"initial busy allows manual refresh only");
   f.initial("ten","manual",-7,stored);check(f.s[0].isEnabled()&&f.s[0].getProgress()==24,"successful later inspect enables known supported controls");
  }
  try(Fixture f=new Fixture()){
   f.initial("legacy5","auto",0,new int[]{4,4,-2,-2,-2});f.r.replies.add(operationBusy());f.p.refresh();f.settle();
   check((Boolean)field(f.p,"legacyFive"),"busy inspect preserves observed legacy layout");
   check(((Switch)field(f.p,"enabled")).isChecked()&&f.s[0].isEnabled(),"busy inspect preserves observed enabled support");
   check(!(Boolean)field(f.p,"restoreRequired")&&text(f.p,"state").contains("State was not checked"),"busy inspect is explicitly unchecked");
   check(f.r.calls.size()==2&&f.h.count()==0,"busy inspect has no queued write or refresh");
  }
  try(Fixture f=new Fixture()){
   f.initial("ten","manual",-7,new int[10]);f.s[0].user(15);f.h.fire();f.calls(2);
   f.s[0].begin();f.s[0].user(19);f.r.replies.add(operationBusy());f.settle();
   check(((Switch)field(f.p,"enabled")).isChecked(),"busy SET restores last observed enable state");
   check(f.s[0].isEnabled()&&!(Boolean)field(f.p,"restoreRequired"),"busy SET cannot force recovery");
   check(f.s[0].getProgress()==19&&((SeekBar)field(f.p,"manualPreamp")).getProgress()==41,"busy SET retains latest band and preamp draft");
   check(f.h.count()==0&&!(Boolean)field(f.p,"pending"),"busy SET cancels newer queued revision");
   f.s[0].user(21);f.s[0].end();f.h.fire();check(f.r.calls.size()==2,"remaining touch gesture cannot retry after busy");
   check(f.a.getSharedPreferences("experimental_system_eq_v2",0).getInt("band0",0)==9,"canceled gesture still retains saved draft");
   f.r.replies.add(result("ten",1,"manual",-7,new int[10],0,0,false));f.p.refresh();f.settle();
   check(f.r.calls.get(2).inspect&&f.h.count()==0,"manual refresh is read only");
   check(f.s[0].getProgress()==21&&text(f.p,"state").contains("Slider changes are not applied"),"refresh cannot claim retained draft is applied");
   f.s[0].begin();f.s[0].user(20);f.s[0].end();f.h.fire();f.calls(4);
   check(f.r.calls.get(3).gains[0]==8,"a new gesture can explicitly submit draft");
   int[] applied=new int[10];applied[0]=8;f.r.replies.add(result("ten",1,"manual",-7,applied,0,0,false));f.settle();
   check(!(Boolean)field(f.p,"unappliedDraft")&&!text(f.p,"state").contains("not applied"),"successful retry clears unapplied draft warning");
  }
  for(boolean startingEnabled:new boolean[]{false,true})try(Fixture f=new Fixture()){
   f.r.replies.add(result("ten",startingEnabled?1:0,"manual",-7,stored,0,0,false));f.p.refresh();f.settle();
   ((Switch)field(f.p,"enabled")).setChecked(!startingEnabled);f.h.fire();f.calls(2);f.r.replies.add(operationBusy());f.settle();
   check(((Switch)field(f.p,"enabled")).isChecked()==startingEnabled,"busy toggle preserves observed state, not rejected request");
   check(!(Boolean)field(f.p,"restoreRequired")&&f.s[0].isEnabled(),"busy toggle keeps controls usable");
   check(text(f.p,"state").contains("change did not start")&&f.h.count()==0,"rejected toggle is explicit and not retried");
   f.r.replies.add(result("ten",startingEnabled?1:0,"manual",-7,stored,0,0,false));f.p.refresh();f.settle();
   check(!(Boolean)field(f.p,"unappliedDraft"),"identical observed sliders need no draft warning");
  }
  for(int waiting:new int[]{0,1})try(Fixture f=new Fixture()){
   f.r.replies.add(result("ten",0,"manual",-7,stored,1,waiting,false));f.p.refresh();f.settle();
   f.r.replies.add(operationBusy());f.p.refresh();f.settle();
   check((Boolean)field(f.p,"restoreRequired")&&(Boolean)field(f.p,"restoreWaiting")== (waiting==1),"busy cannot erase real recovery state");
   check(!f.s[0].isEnabled()&&!((Switch)field(f.p,"enabled")).isEnabled(),"real pending recovery stays locked");
   check(((Button)field(f.p,"refresh")).isEnabled()&&f.h.count()==0,"recovery busy allows manual refresh without retry");
  }
  try(Fixture f=new Fixture()){
   f.initial("ten","manual",-7,stored);f.r.replies.add(new RootClient.Result(124,"operation_busy=1\nsuccess=0\n",true));f.p.refresh();f.settle();
   check((Boolean)field(f.p,"restoreRequired")&&!f.s[0].isEnabled(),"timeout is not a confirmed pre-operation rejection");
   check(text(f.p,"state").contains("timed out"),"unknown timeout keeps conservative state");
  }
  // A read that was refused changes nothing: the faders stay usable and Restore filters is not offered.
  try(Fixture f=new Fixture()){
   f.initial("ten","manual",-7,stored);
   // An update of GameWindow while the EQ was on: the device is unsupported, the backend marks the filters
   // for restoring, and Restore filters would be refused. No restore notice; the state line names the restart.
   f.r.replies.add(new RootClient.Result(1,"eq_supported=0\neq_status=unsupported\neq_enabled=0\neq_restore_required=1\neq_restore_waiting=0\nerror=Unknown AYA GameWindow version; EQ repair requires the inspected APK\nsuccess=0\n",false));f.p.refresh();f.settle();
   check((Boolean)field(f.p,"restoreRequired")&&!f.p.needsRestore(),"unsupported: the filters are marked, but the user is not asked to restore them");
   check(((android.view.View)field(f.p,"restoreRow")).getVisibility()==android.view.View.GONE,"unsupported: no Restore filters row");
   check(!"Speaker EQ needs restoring".equals(f.p.attention()),"unsupported: the Overview page is not told to restore");
   check(f.p.stateText().endsWith(" Restart the device to put the original speaker filters back."),"unsupported: the state line names the restart: "+f.p.stateText());
   // Supported again (the app learned the new GameWindow): the same mark asks for the restore as before.
   f.r.replies.add(result("ten",0,"manual",-7,stored,1,0,false));f.p.refresh();f.settle();
   check(f.p.needsRestore()&&"Speaker EQ needs restoring".equals(f.p.attention())&&!f.p.stateText().contains("Restart the device"),"supported again: the restore notice is back");
   f.r.replies.add(result("ten",1,"manual",-7,stored,0,0,false));f.p.refresh();f.settle();
   check(!(Boolean)field(f.p,"restoreRequired")&&f.p.attention()==null,"and gone once restored");
  }
  try(Fixture f=new Fixture()){
   f.initial("ten","manual",-7,stored);f.r.replies.add(new RootClient.Result(1,"success=0\r\nerror=process_memory_unavailable\r\n",false));f.p.refresh();f.settle();
   check(!(Boolean)field(f.p,"restoreRequired")&&f.s[0].isEnabled(),"a refused read is not a failed change");
   check(((Switch)field(f.p,"enabled")).isChecked(),"and the switch keeps what the device last reported");
   check(((Button)field(f.p,"reset")).getText().toString().equals("Reset flat")&&((Button)field(f.p,"refresh")).isEnabled(),"Reset flat, with Refresh EQ at hand");
   check(((android.view.View)field(f.p,"restoreRow")).getVisibility()==android.view.View.GONE&&f.p.attention()==null,"no restore notice for a refused read");
   // A write that fails the same way is still treated as unfinished.
   f.s[0].setProgress(20);field(f.p,"pending");f.r.replies.add(new RootClient.Result(1,"success=0\nerror=process_memory_unavailable\n",false));
   ((Button)field(f.p,"reset")).performClick();f.h.fire();f.calls(3);f.settle();
   check((Boolean)field(f.p,"restoreRequired"),"a failed write still asks for Restore filters");
  }
  // A fader change still waiting out its delay is sent when the page is closed, exactly once.
  {
   Fixture f=new Fixture();f.initial("ten","manual",-7,stored);
   ((Button)field(f.p,"reset")).performClick();
   check((Boolean)field(f.p,"pending")&&f.r.calls.size()==1,"the change waits its delay");
   f.r.replies.add(result("ten",1,"manual",0,new int[10],0,0,false));
   long before=SystemEqPanel.WRITES.get();
   f.p.dispose();f.calls(2);
   check(!f.r.calls.get(1).inspect&&f.r.calls.get(1).enabled&&java.util.Arrays.equals(f.r.calls.get(1).gains,new int[10]),"closing sends what the faders showed");
   long end=System.nanoTime()+2_000_000_000L;while(SystemEqPanel.WRITING.get()>0&&System.nanoTime()<end){f.a.flush();Thread.sleep(1);}f.a.flush();
   check(SystemEqPanel.WRITING.get()==0&&SystemEqPanel.WRITES.get()==before+1,"and the write is counted, so the next page reads the device");
   f.p.dispose();f.a.flush();Thread.sleep(20);check(f.r.calls.size()==2,"closing again sends nothing");
  }
  // Nothing waiting: closing the page sends nothing.
  {
   Fixture f=new Fixture();f.initial("ten","manual",-7,stored);f.p.dispose();f.a.flush();Thread.sleep(20);
   check(f.r.calls.size()==1,"a page with no waiting change closes without a write");
  }
  // Presets, the remembered on/off intent used after a restart, and the response curve.
  try(Fixture f=new Fixture()){
   android.content.SharedPreferences prefs=f.a.getSharedPreferences("experimental_system_eq_v2",0);
   f.r.replies.add(result("ten",0,"auto",0,new int[10],0,0,false));f.p.refresh();f.settle();
   check(!prefs.contains("eq_on_intent"),"reading an EQ that is off records no intent");
   Button[] presets=field(f.p,"presets");presets[1].performClick();
   int[] bass={0,0,0,-2,-5,-6,-6,-6,-6,-6};for(int i=0;i<10;i++)check(f.s[i].getProgress()==bass[i]+12,"preset moves every fader");
   check(prefs.getInt("band5",0)==-6,"preset is kept as the draft");f.h.fire();f.calls(2);
   RootClient.Call c=f.r.calls.get(1);check(!c.inspect&&!c.enabled&&Arrays.equals(c.gains,bass),"preset is an ordinary change and never enables EQ");
   f.r.replies.add(result("ten",0,"auto",0,bass,0,0,false));f.settle();check(!prefs.contains("eq_on_intent"),"saving a draft is not an enable");
   Switch on=field(f.p,"enabled");on.setChecked(true);f.h.fire();f.calls(3);
   check(!prefs.getBoolean("eq_on_intent",false),"intent waits for the backend to confirm");
   f.r.replies.add(result("ten",1,"auto",0,bass,0,0,false));f.settle();check(prefs.getBoolean("eq_on_intent",false),"confirmed enable is remembered");
   EqCurveView curve=field(f.p,"curve");check(curve.active&&curve.usable&&Arrays.equals(curve.gains,bass)&&Math.abs(curve.preamp+.05f)<1e-4,"cut-only preset costs only the fixed 0.05 dB margin");
   check(f.p.stateLevel()==SystemEqPanel.LEVEL_ON,"confirmed enable is shown as on");
   f.r.replies.add(result("ten",0,"auto",0,bass,0,0,false));f.p.refresh();f.settle();
   check(!on.isChecked()&&prefs.getBoolean("eq_on_intent",false),"an EQ stopped by the backend is still wanted after a restart");
   on.setChecked(true);f.h.fire();f.calls(5);f.r.replies.add(result("ten",0,"auto",0,bass,1,0,true));f.settle();
   check(prefs.getBoolean("eq_on_intent",false)&&f.p.stateLevel()==SystemEqPanel.LEVEL_ATTENTION,"a failed enable changes no intent");
   ((Button)field(f.p,"restore")).performClick();check(!prefs.getBoolean("eq_on_intent",true),"Restore filters is an explicit off");
   f.h.fire();f.calls(6);f.r.replies.add(result("ten",0,"auto",0,bass,0,0,false));f.settle();
   presets[1].setEnabled(true);f.s[0].user(24);check(text(f.p,"headroom").equals("Automatic preamp: −6.05 dB")&&Math.abs(curve.preamp+6.05f)<1e-4,"boost shows the automatic preamp on the curve");
   Switch boot=field(f.p,"restoreOnBoot");check(boot.isChecked(),"restart restore defaults on");boot.setChecked(false);
   check(!prefs.getBoolean("restore_on_boot",true),"restart restore opt-out is saved");
   check(text(f.p,"bootResult").contains("No restart restore"),"no invented restart result");
  }
  try(Fixture f=new Fixture()){
   android.content.SharedPreferences prefs=f.a.getSharedPreferences("experimental_system_eq_v2",0);
   f.initial("ten","auto",0,new int[10]);check(prefs.getBoolean("eq_on_intent",false),"an EQ already on before the update is remembered");
   ((Switch)field(f.p,"enabled")).setChecked(false);check(!prefs.getBoolean("eq_on_intent",true),"switching off is remembered at once");
   f.h.fire();f.calls(2);f.r.replies.add(result("ten",0,"auto",0,new int[10],0,0,false));f.settle();
   f.r.replies.add(result("ten",1,"auto",0,new int[10],0,0,false));f.p.refresh();f.settle();
   check(!prefs.getBoolean("eq_on_intent",true),"an inspection cannot overrule a recorded off");
   prefs.edit().putString("boot_restore_outcome","not_ready").putLong("boot_restore_time",1000L).apply();f.p.updateBootResult();
   check(text(f.p,"bootResult").contains("Ayaneo Equalizer was not ready"),"restart result is reported");
  }
  // A curve of its own for one speaker path, and the user's named presets.
  try(Fixture f=new Fixture()){
   android.content.SharedPreferences prefs=f.a.getSharedPreferences("experimental_system_eq_v2",0);
   f.r.replies.add(result("ten",0,"auto",0,new int[10],0,0,false));f.p.refresh();f.settle();
   RadioButton[] scopes=field(f.p,"scopes");Button[] presets=field(f.p,"presets");
   check(scopes[0].isChecked()&&text(f.p,"pathSummary").equals("One curve for every speaker path · Flat")&&presets[0].isSelected(),"starts with one curve for all paths");
   int[] bass={0,0,0,-2,-5,-6,-6,-6,-6,-6};int[] flat=new int[10];
   scopes[2].setChecked(true);check(f.h.count()==0&&f.r.calls.size()==1,"choosing a path sends nothing");
   presets[1].performClick();f.h.fire();f.calls(2);
   RootClient.Call c=f.r.calls.get(1);
   check(c.paths!=null&&Arrays.equals(c.paths[0],flat)&&Arrays.equals(c.paths[1],bass)&&Arrays.equals(c.paths[2],flat)&&Arrays.equals(c.modes,new String[]{"auto","auto","auto"})&&!c.enabled,"a preset chosen for ULL reaches ULL only");
   check(prefs.getInt("band5_ull",0)==-6&&prefs.getInt("band5",9)==0&&prefs.getInt("band5_media",9)==0,"each path keeps its own draft");
   f.r.replies.add(pathsResult(0,flat,bass,flat));f.settle();
   check(text(f.p,"pathSummary").equals("Editing ULL only. The other paths keep their curve.")==false&&text(f.p,"pathSummary").startsWith("Primary: Flat · ULL: Bass · Media: Flat"),"summary names each path's curve: "+text(f.p,"pathSummary"));
   check(presets[1].isSelected()&&!presets[0].isSelected(),"the chip of the shown path is marked");
   scopes[1].setChecked(true);for(int i=0;i<10;i++)check(f.s[i].getProgress()==12,"Primary shows its own flat curve");
   check(presets[0].isSelected()&&f.h.count()==0,"switching path only changes what is shown");
   // Media gets a manual level of its own.
   scopes[3].setChecked(true);((RadioButton)field(f.p,"manualHeadroom")).setChecked(true);((SeekBar)field(f.p,"manualPreamp")).user(40);f.s[9].user(14);
   f.h.fire();f.calls(3);c=f.r.calls.get(2);
   check(Arrays.equals(c.modes,new String[]{"auto","auto","manual"})&&Arrays.equals(c.preamps,new int[]{0,0,-8})&&c.paths[2][9]==2&&Arrays.equals(c.paths[1],bass),"preamp choice is per path");
   int[] media=flat.clone();media[9]=2;f.r.replies.add(pathsResult(0,flat,bass,media));f.settle();
   scopes[2].setChecked(true);check(((RadioButton)field(f.p,"autoHeadroom")).isChecked()&&f.s[5].getProgress()==6,"returning to ULL shows ULL's curve and preamp choice");
   // Save ULL's curve under a name, change it, bring it back on another path.
   check(!((Button)field(f.p,"savePreset")).isEnabled(),"saving needs a host for its dialog");
   final String[] asked={null};final boolean[] managed={false};final boolean[] opened={false};final int[] toggled={0};
   check(!((Button)field(f.p,"fullScreen")).isEnabled(),"the full-screen editor needs a host too");
   f.p.setPresetHost(new SystemEqPanel.PresetHost(){public void askPresetName(String s){asked[0]=s;} public void managePresets(){managed[0]=true;} public void openEditor(){opened[0]=true;} public void toggleSample(){toggled[0]++;}});
   f.s[0].user(8);f.h.fire();f.calls(4);int[] mine=bass.clone();mine[0]=-4;f.r.replies.add(pathsResult(0,flat,mine,media));f.settle();
   check(text(f.p,"pathSummary").contains("ULL: Custom"),"a hand-made curve is called Custom");
   ((Button)field(f.p,"savePreset")).performClick();check("Custom 1".equals(asked[0]),"a free name is suggested");
   check(!f.p.saveCustom(" \t ")&&f.p.saveCustom("  Bass   Custom ")&&f.p.presetLibrary().size()==1&&f.p.presetLibrary().name(0).equals("Bass Custom"),"saved under a cleaned name");
   check(prefs.getString("custom_presets","").equals("Bass Custom\tauto;0;-4,0,0,-2,-5,-6,-6,-6,-6,-6"),"stored form: "+prefs.getString("custom_presets",""));
   java.util.List<Button> chips=field(f.p,"customChips");check(chips.size()==1&&chips.get(0).isSelected()&&chips.get(0).getText().equals("Bass Custom"),"own preset appears as a marked chip");
   check(text(f.p,"pathSummary").contains("ULL: Bass Custom")&&f.r.calls.size()==4,"saving sends nothing and names the path");
   ((Button)field(f.p,"editPresets")).performClick();check(managed[0],"own presets can be managed");
   scopes[1].setChecked(true);chips.get(0).performClick();f.h.fire();f.calls(5);c=f.r.calls.get(4);
   check(Arrays.equals(c.paths[0],mine)&&Arrays.equals(c.paths[1],mine)&&Arrays.equals(c.paths[2],media),"own preset applied to Primary only");
   f.r.replies.add(pathsResult(0,mine,mine,media));f.settle();
   // All paths: one change sets every path, and the proven single-curve request is used again.
   scopes[0].setChecked(true);check(text(f.p,"pathSummary").contains("A change made here sets all three paths."),"warns before overwriting separate curves");
   presets[0].performClick();f.h.fire();f.calls(6);c=f.r.calls.get(5);
   check(c.paths==null&&Arrays.equals(c.gains,flat)&&"auto".equals(c.mode),"equal paths use the single-curve request");
   f.r.replies.add(result("ten",0,"auto",0,flat,0,0,false));f.settle();
   check(text(f.p,"pathSummary").equals("One curve for every speaker path · Flat"),"back to one curve");
   check(f.p.renameCustom(0,"Mine")&&chips.get(0).getText().equals("Mine"),"rename");f.p.deleteCustom(0);
   check(chips.isEmpty()&&prefs.getString("custom_presets","x").isEmpty()&&!((Button)field(f.p,"editPresets")).isEnabled(),"delete");
   // The full-screen editor is a second view of this panel: its faders go through the same path.
   ((Button)field(f.p,"fullScreen")).performClick();check(opened[0],"Full screen asks the host for the editor");
   final int[] drawn={0};f.p.setEditor(()->drawn[0]++);check(drawn[0]==1,"the editor is drawn when it opens");
   f.p.editorBand(3,16);check(f.s[3].getProgress()==16&&f.p.bandProgress(3)==16&&drawn[0]>1,"an editor fader moves the page's fader and redraws");
   f.h.fire();f.calls(7);c=f.r.calls.get(6);check(c.paths==null&&c.gains[3]==4,"an editor change is sent like a page change");
   int[] edited=flat.clone();edited[3]=4;f.r.replies.add(result("ten",0,"auto",0,edited,0,0,false));f.settle();
   f.p.editorTouch(true);f.p.editorBand(4,10);f.h.fire();check(f.r.calls.size()==7,"nothing is sent while an editor fader is held");
   f.p.editorTouch(false);f.h.fire();f.calls(8);check(f.r.calls.get(7).gains[4]==-2,"letting go sends the change once");
   edited[4]=-2;f.r.replies.add(result("ten",0,"auto",0,edited,0,0,false));f.settle();
   check(f.p.bandsUsable()&&f.p.presetsUsable()&&f.p.scopeUsable(2)&&f.p.resetUsable()&&f.p.resetLabel().equals("Reset flat"),"the editor reads what is usable from the page");
   // The editor's Save asks for a name like the page's own, and the sample music is the host's to play.
   asked[0]=null;check(f.p.saveUsable(),"the editor may save");f.p.saveShown();check(asked[0]!=null&&asked[0].startsWith("Custom"),"the editor's Save asks for a name: "+asked[0]);
   int sent=f.r.calls.size();
   check(f.p.sampleUsable()&&!f.p.samplePlaying()&&((Button)field(f.p,"sample")).getText().equals("Play sample"),"the sample starts stopped");
   ((Button)field(f.p,"sample")).performClick();f.p.toggleSample();check(toggled[0]==2,"the page's button and the editor's ask the host");
   int shown=drawn[0];f.p.setSample(true,"Playing on Primary.");
   check(f.p.samplePlaying()&&((Button)field(f.p,"sample")).getText().equals("Stop sample")&&f.p.sampleNote().equals("Playing on Primary.")&&drawn[0]>shown,"playing is shown on the page and in the editor");
   f.p.setSample(false,"");check(!f.p.samplePlaying()&&((Button)field(f.p,"sample")).getText().equals("Play sample")&&f.p.sampleNote().startsWith("A short tune"),"stopped again");
   // The idle line names the path the sample will use: the one being edited.
   check(f.p.sampleNote().endsWith("Plays on Primary; choose ULL or Media to hear those paths."),"all paths plays on Primary: "+f.p.sampleNote());
   f.p.setScope(2);check(f.p.sampleNote().endsWith("Plays on ULL."),"the ULL scope plays on ULL: "+f.p.sampleNote());
   f.p.setScope(3);check(f.p.sampleNote().endsWith("Plays on Media."),"the Media scope plays on Media");
   f.p.setSample(true,"Playing on Media.");f.p.setScope(1);check(f.p.sampleNote().equals("Playing on Media."),"a playing sample keeps its line when the scope changes");
   f.p.setSample(false,"");check(f.p.sampleNote().endsWith("Plays on Primary."),"and names the new path once stopped");
   f.p.setScope(0);
   check(f.r.calls.size()==sent,"the sample sends nothing to the EQ backend");
   int before=drawn[0];f.p.setEditor(null);f.s[0].user(13);check(drawn[0]==before,"a closed editor is not drawn again");
   f.h.fire();f.calls(9);edited[0]=1;f.r.replies.add(result("ten",0,"auto",0,edited,0,0,false));f.settle();
   // Presets from a file are added; nothing is replaced and nothing is sent.
   Library file=SystemEqPanel.parsePresets("Night\tauto;0;-4,0,0,-2,-5,-6,-6,-6,-6,-6\nBroken\tnonsense\n");
   check(file.size()==1,"a line that is not a preset is dropped");
   int[] counts=f.p.mergeCustom(file);check(counts[0]==1&&counts[1]==0&&counts[2]==0&&chips.size()==1&&chips.get(0).getText().equals("Night"),"an imported preset appears as a chip");
   counts=f.p.mergeCustom(file);check(counts[0]==0&&counts[1]==1&&f.p.presetLibrary().size()==1,"a preset already there is skipped");
   check(f.r.calls.size()==9,"importing sends nothing");
   check(Help.count>20,"controls carry an explanation for Y: "+Help.count);
  }
  // Separate curves saved by the backend come back on each path when the app opens.
  try(Fixture f=new Fixture()){
   // A change waits while a speaker path the app let go of is still closing, and goes out afterwards.
   f.initial("ten","manual",0,new int[10]);
   final long[] closing={3000};f.p.setSettleWait(()->closing[0]);
   f.s[1].user(15);f.h.fire();
   check(f.r.calls.size()==1&&text(f.p,"state").contains("Waiting for a speaker path")&&(Boolean)field(f.p,"pending")&&f.h.count()==1&&!f.p.working(),"a change is held back while a path closes");
   f.p.refresh();check(f.r.calls.size()==1,"and nothing else is sent meanwhile");
   closing[0]=0;f.h.fire();f.calls(2);check(f.r.calls.get(1).gains[1]==3&&f.p.working(),"it goes out once the path has closed");
   int[] sent=new int[10];sent[1]=3;f.r.replies.add(result("ten",1,"manual",0,sent,0,0,false));f.settle();check(!f.p.working(),"and is finished like any other");
  }
  try(Fixture f=new Fixture()){
   int[] a={1,0,0,0,0,0,0,0,0,0},b={0,2,0,0,0,0,0,0,0,0},m={0,0,3,0,0,0,0,0,0,0};
   f.r.replies.add(pathsResult(1,a,b,m));f.p.refresh();f.settle();
   RadioButton[] scopes=field(f.p,"scopes");check(f.s[0].getProgress()==13&&f.h.count()==0,"All paths shows the first path without sending");
   scopes[2].setChecked(true);check(f.s[1].getProgress()==14&&f.s[0].getProgress()==12,"ULL restored");
   scopes[3].setChecked(true);check(f.s[2].getProgress()==15,"Media restored");
   check(text(f.p,"state").startsWith("On"),"state: "+text(f.p,"state"));
   // A malformed per-path answer is never half applied.
   try(Fixture g=new Fixture()){
    RootClient.Result bad=pathsResult(1,a,b,m);g.r.replies.add(new RootClient.Result(0,bad.output.replace("eq_gains_media=0,0,3","eq_gains_media=0,0,99"),false));g.p.refresh();g.settle();
    for(SeekBar s:g.s)check(s.getProgress()==12,"malformed path settings are ignored as a whole");
   }
  }
  // Curve peak: the request carries the curve's own highest point, rounded up to 0.5 dB.
  try(Fixture f=new Fixture()){
   f.initial("ten","auto",0,new int[10]);
   int[] curve={4,4,4,2,2,-6,-6,-6,-6,-6};
   ((RadioButton)field(f.p,"peakHeadroom")).setChecked(true);
   for(int i=0;i<10;i++)f.s[i].user(curve[i]+12);
   check(f.h.lastDelay==350,"short default delay "+f.h.lastDelay);
   check(text(f.p,"headroom").equals("Curve peak preamp: −4 dB"),"peak text "+text(f.p,"headroom"));
   check(((EqCurveView)field(f.p,"curve")).preamp==-4f,"curve offset");
   f.r.replies.add(result("ten",1,"peak",-8,curve,0,0,false));f.h.fire();f.calls(2);f.settle();
   RootClient.Call c=f.r.calls.get(1);check(c.mode.equals("peak")&&c.preamp==-8&&Arrays.equals(c.gains,curve),"peak request "+c.mode+" "+c.preamp);
   check(((RadioButton)field(f.p,"peakHeadroom")).isChecked(),"peak kept after the answer");
   // A curve that only cuts costs nothing.
   for(int i=0;i<5;i++)f.s[i].user(12);
   f.r.replies.add(result("ten",1,"peak",0,new int[]{0,0,0,0,0,-6,-6,-6,-6,-6},0,0,false));f.h.fire();f.calls(3);f.settle();
   check(f.r.calls.get(2).preamp==0,"cut-only peak is 0 dB");
   // Delay EQ writes: fader changes wait the chosen time; the on/off switch does not.
   SeekBar delay=field(f.p,"writeDelay");delay.user(3);
   check(text(f.p,"writeDelayValue").equals("3 s")&&f.a.getSharedPreferences(EqPrefs.FILE,0).getInt(EqPrefs.WRITE_DELAY,-1)==3,"delay saved");
   f.s[0].user(14);check(f.h.lastDelay==3000,"fader waits the delay "+f.h.lastDelay);
   ((Switch)field(f.p,"enabled")).setChecked(false);check(f.h.lastDelay==350,"switch is prompt "+f.h.lastDelay);
   delay.user(0);check(text(f.p,"writeDelayValue").equals("Off"),"delay off text");
   f.s[0].user(15);check(f.h.lastDelay==350,"off is the short default");
   delay.user(10);f.s[0].user(16);check(f.h.lastDelay==10000,"ten seconds at most");
  }
  System.out.println("PANEL_STATE_CHECKS_PASSED");
 }
}
"""


class SystemEqPanelTests(unittest.TestCase):
    def test_actual_panel_state_transitions(self):
        if not shutil.which('java'):
            self.skipTest('JDK required')
        with tempfile.TemporaryDirectory(prefix='eq-panel-test-') as tmp:
            directory=Path(tmp)
            sources=[]
            for name, text in STUBS.items():
                path=directory/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_text(text);sources.append(str(path))
            harness=directory/'dev/dmgaudio/fix/PanelHarness.java';harness.write_text(HARNESS)
            result=subprocess.run(['java','com.sun.tools.javac.Main','-encoding','UTF-8','-d',str(directory),*sources,str(PANEL),str(PANEL.with_name('EqPrefs.java')),str(PANEL.with_name('EqSpec.java')),str(PANEL.with_name('EqResponse.java')),str(PANEL.with_name('Library.java')),str(PANEL.with_name('PresetFile.java')),str(harness)],capture_output=True,text=True,timeout=30)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['java','-cp',str(directory),'dev.dmgaudio.fix.PanelHarness'],capture_output=True,text=True,timeout=20)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertEqual(result.stdout,'PANEL_STATE_CHECKS_PASSED\n')


if __name__=='__main__':
    unittest.main()
