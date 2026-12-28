"""Exercise Java DSP option arguments, status labels and saved drafts without a device.

The Activity lifecycle checks allocate views without Android constructors. The small
framework fakes hold selection state only; no root call or DSP operation is run.
"""
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SDK = next((path for path in [
    Path(os.environ.get('DMG_ANDROID_SDK', str(ROOT / '.build/sdk'))) / 'platforms/android-35/android.jar',
    Path('/tmp/dmg-android-sdk/platforms/android-35/android.jar'),
] if path.is_file()), None)

FAKES = {
    'android/graphics/Color.java': '''package android.graphics; public class Color {
        public static final int TRANSPARENT=0;
        public static int rgb(int a,int b,int c){return 0;}
        public static int argb(int a,int b,int c,int d){return 0;}
    }''',
    'android/widget/Switch.java': '''package android.widget; public class Switch extends CompoundButton {
        private boolean checked;
        public Switch(android.content.Context c){super(c);}
        public boolean isChecked(){return checked;} public void setChecked(boolean v){checked=v;}
    }''',
    'android/widget/TextView.java': '''package android.widget; public class TextView extends android.view.View {
        public TextView(android.content.Context c){super(c);} public void setText(CharSequence s){}
    }''',
    'android/os/Bundle.java': '''package android.os; import java.util.*; public class Bundle {
        private final Map<String,Object> values=new HashMap<>();
        public void putBoolean(String k,boolean v){values.put(k,v);}
        public boolean getBoolean(String k,boolean d){return values.containsKey(k)?(Boolean)values.get(k):d;}
        public void putString(String k,String v){values.put(k,v);}
        public String getString(String k,String d){return values.containsKey(k)?(String)values.get(k):d;}
        public String getString(String k){return getString(k,null);}
        public void putInt(String k,int v){values.put(k,v);}
        public int getInt(String k,int d){return values.containsKey(k)?(Integer)values.get(k):d;}
    }''',
    'android/app/Activity.java': '''package android.app; public class Activity extends android.content.ContextWrapper {
        public Activity(){super(null);} protected void onSaveInstanceState(android.os.Bundle b){}
    }''',
}

HARNESS = r'''package dev.dmgaudio.fix;
import java.lang.reflect.*;
import java.util.*;
import android.widget.*;
import android.os.Bundle;
import sun.misc.Unsafe;

public final class FactoryDspHarness {
    static void check(boolean value,String message){if(!value)throw new AssertionError(message);}
    static Object get(Object object,String name)throws Exception{
        Field f=MainActivity.class.getDeclaredField(name);f.setAccessible(true);return f.get(object);
    }
    static void set(Object object,String name,Object value)throws Exception{
        Field f=MainActivity.class.getDeclaredField(name);f.setAccessible(true);f.set(object,value);
    }
    static Unsafe allocator()throws Exception{
        Field f=Unsafe.class.getDeclaredField("theUnsafe");f.setAccessible(true);return (Unsafe)f.get(null);
    }
    static MainActivity activity(Map<String,String> status)throws Exception{
        Unsafe a=allocator(); MainActivity result=(MainActivity)a.allocateInstance(MainActivity.class);
        for(String name:new String[]{"volumeSwitch","gateSwitch","precisionSwitch","eqPeriodicSwitch",
                "expanderLlSwitch","expanderUllSwitch","expanderMediaSwitch",
                "ullBassBypassSwitch","mediaGainUnitySwitch","exactMusicSwitch","exactUllSwitch"}) set(result,name,a.allocateInstance(Switch.class));
        // The real segmented control: its selection is plain state and needs no views.
        for(String name:new String[]{"eqModeControl","volumeModeControl","gamePathControl"}) set(result,name,a.allocateInstance(Segmented.class));
        set(result,"diagnosticText",a.allocateInstance(TextView.class));
        set(result,"status",status); return result;
    }
    static void invoke(MainActivity activity,String name,Class<?> argType,Object arg)throws Exception{
        Method m=MainActivity.class.getDeclaredMethod(name,argType);m.setAccessible(true);m.invoke(activity,arg);
    }
    static void selections(MainActivity a,boolean ull,boolean media)throws Exception{
        check(((Switch)get(a,"ullBassBypassSwitch")).isChecked()==ull,"ULL selection");
        check(((Switch)get(a,"mediaGainUnitySwitch")).isChecked()==media,"Media selection");
    }
    static void lifecycle()throws Exception{
        Map<String,String> status=new HashMap<>();status.put("root","1");
        MainActivity a=activity(status);
        invoke(a,"restoreUiState",Bundle.class,new Bundle());
        selections(a,false,false);
        invoke(a,"readRequestedSelections",String.class,"inspect");
        selections(a,false,false);
        status.put("ull_bass_bypass_requested","1");status.put("media_gain_unity_requested","0");
        invoke(a,"readRequestedSelections",String.class,"inspect");selections(a,true,false);
        // Draft differs from saved backend state. Rotation must keep the draft and its loaded flag.
        ((Switch)get(a,"ullBassBypassSwitch")).setChecked(false);
        ((Switch)get(a,"mediaGainUnitySwitch")).setChecked(true);
        Bundle saved=new Bundle();a.onSaveInstanceState(saved);
        check(saved.getBoolean("configurationLoaded",false),"retain initial inspection completion");
        MainActivity rotated=activity(new HashMap<>());
        ((Segmented)get(a,"volumeModeControl")).setSelection(1);((Segmented)get(a,"eqModeControl")).setSelection(0);
        Bundle modes=new Bundle();a.onSaveInstanceState(modes);
        check(modes.getInt("eq",1)==0,"rotation keeps the Ayaneo EQ choice");
        invoke(rotated,"restoreUiState",Bundle.class,saved);selections(rotated,false,true);
        check(((Segmented)get(rotated,"eqModeControl")).getSelectedItemPosition()==1,"default Ayaneo EQ choice is Use AYA Settings");
        check("1".equals(status.get("ull_bass_bypass_requested")),"draft did not change saved ULL choice");
        check("0".equals(status.get("media_gain_unity_requested")),"draft did not change saved Media choice");
        status.put("ull_bass_bypass_requested","0");status.put("media_gain_unity_requested","0");
        invoke(a,"readRequestedSelections",String.class,"restore");selections(a,false,false);
        System.out.print("lifecycle passed");
    }
    public static void main(String[] args)throws Exception{
        switch(args[0]){
        case "arguments":{
            Method m=RootClient.class.getDeclaredMethod("applyArguments",boolean.class,boolean.class,
                    String.class,boolean.class,boolean.class,boolean.class,boolean.class,boolean.class);
            m.setAccessible(true);
            String base=(String)m.invoke(null,true,false,"off",true,false,true,false,true);
            String result=base+RootClient.volumeCurveArguments("recommended","");
            if(!"legacy".equals(args[1]))result+=RootClient.factoryDspArguments("1".equals(args[1]),"1".equals(args[2]));
            System.out.print(result);break;
        }
        case "assets":{
            String[] paths=RootClient.assetsForCommand(args[1],args[2]);
            System.out.print(paths==null?"FULL_PAYLOAD":String.join("\n",paths));break;
        }
        case "supported":{
            Map<String,String> s=new HashMap<>();s.put("device_profile",args[1]);s.put("media_gain_unity_supported",args[2]);
            System.out.print(MainActivity.mediaGainUnitySupported(s));break;
        }
        case "mediatext":System.out.print(MainActivity.mediaGainSummary("dmg".equals(args[1]))+"\n"+MainActivity.mediaGainHelp("dmg".equals(args[1])));break;
        case "samplenote":System.out.print(MainActivity.samplePathNote(Integer.parseInt(args[1]),args[2]));break;
        case "box":{
            // root supported magisk module_current reboot_required saved_not_loaded mounted desired ("-" leaves a key out)
            String[] keys={"root","supported","magisk","module_current","reboot_required","saved_not_loaded","expander_mounted_mask","expander_desired_mask"};
            Map<String,String> s=new HashMap<>();
            for(int i=0;i<keys.length;i++)if(!"-".equals(args[i+1]))s.put(keys[i],args[i+1]);
            System.out.print(MainActivity.overviewAction(s)+"|"+MainActivity.updateReason(s));break;
        }
        case "notloaded":{
            Map<String,String> s=new HashMap<>();s.put("reboot_required",args[1]);
            if(!"-".equals(args[2]))s.put("saved_not_loaded",args[2]);s.put("module",args[3]);
            System.out.print(MainActivity.savedNotLoaded(s)+"|"+MainActivity.notLoadedReason(s));break;
        }
        case "description":System.out.print(MainActivity.factoryDspDescription(args[1],"1".equals(args[2]),args[3],
                LiveDsp.Reading.valueOf(args.length>4?args[4]:"NOT_READ"),args.length>5&&"partial".equals(args[5]))
                +"|"+MainActivity.factoryDspLevel(args[1],LiveDsp.Reading.valueOf(args.length>4?args[4]:"NOT_READ")));break;
        case "lifecycle":lifecycle();break;
        case "exacttile":{
            Map<String,String> s=new HashMap<>();
            for(int i=2;i<args.length;i++){int e=args[i].indexOf('=');s.put(args[i].substring(0,e),args[i].substring(e+1));}
            System.out.print(MainActivity.exactVolumeDescription(s,args[1]));break;
        }
        case "exactargs":System.out.print(RootClient.exactVolumeArguments("1".equals(args[1]),"1".equals(args[2])));break;
        case "exact":{
            Map<String,String> s=new HashMap<>();
            for(int i=3;i<args.length;i++){int e=args[i].indexOf('=');s.put(args[i].substring(0,e),args[i].substring(e+1));}
            System.out.print(MainActivity.exactVolumeNote(s,"1".equals(args[1]),"1".equals(args[2]))+"|"+MainActivity.exactVolumeFact(s));break;
        }
        case "boot":{
            RootClient.Result r=new RootClient.Result(Integer.parseInt(args[1]),args[3].replace("|","\n"),"1".equals(args[2]));
            String outcome=BootReceiver.outcome(r);
            System.out.print(BootReceiver.shouldRetry(r)+" "+outcome+" "+EqPrefs.bootRestoreNeedsAttention(outcome)
                    +" "+!EqPrefs.describeBootRestore(outcome).contains("see the saved details"));break;
        }
        default:throw new IllegalArgumentException("Unknown operation");
        }
    }
}
'''


class FactoryDspClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not SDK or not shutil.which('java'):
            raise unittest.SkipTest('JDK and Android API 35 SDK required')
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        directory = Path(cls.temp.name)
        resource = directory / 'R.java'
        # Resource ids are only compiled against here; every drawable in the project gets one.
        names = sorted({path.stem for path in (ROOT / 'app/src/main/res').glob('drawable*/*')})
        resource.write_text('package dev.dmgaudio.fix; public class R { public static class drawable { '
                            + ' '.join(f'public static final int {name}={index + 1};' for index, name in enumerate(names))
                            + ' }}')
        sources = list((ROOT / 'app/src/main/java').rglob('*.java')) + [resource]
        # Compile the production classes against the real Android API, then install tiny
        # host fakes only for the methods exercised by this test harness.
        subprocess.run(['java', 'com.sun.tools.javac.Main', '-encoding', 'UTF-8', '-cp', str(SDK),
                        '-d', str(directory), *map(str, sources)], check=True, capture_output=True, timeout=30)
        fakes = []
        for name, code in FAKES.items():
            path = directory / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(code)
            fakes.append(path)
        harness = directory / 'FactoryDspHarness.java'
        harness.write_text(HARNESS)
        cls.classpath = os.pathsep.join([str(directory), str(SDK)])
        subprocess.run(['java', 'com.sun.tools.javac.Main', '-encoding', 'UTF-8', '-cp', cls.classpath,
                        '-d', str(directory), *map(str, fakes), str(harness)],
                       check=True, capture_output=True, timeout=30)

    def invoke(self, *args):
        result = subprocess.run(['java', '-cp', self.classpath, 'dev.dmgaudio.fix.FactoryDspHarness', *args],
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return result.stdout

    def test_option_positions_and_all_independent_combinations(self):
        base = ['apply', '1', '0', 'off', '1', '0', '0', '1', '0', '1', 'recommended', '']
        self.assertEqual(shlex.split(self.invoke('arguments', 'legacy')), base)
        for ull in ['0', '1']:
            for media in ['0', '1']:
                self.assertEqual(shlex.split(self.invoke('arguments', ull, media)), base + [ull, media])

    def test_exact_volume_arguments_follow_the_factory_dsp_pair(self):
        # Off sends "0 0": the backend then writes no exact-volume keys and stages no file.
        for music in ['0', '1']:
            for ull in ['0', '1']:
                self.assertEqual(shlex.split(self.invoke('exactargs', music, ull)), [music, ull])
        source = (ROOT / 'app/src/main/java/dev/dmgaudio/fix/MainActivity.java').read_text()
        self.assertIn('ullBassBypass, mediaGainUnity, exactMusic, exactUll, gamePath, usbEq)\n                    : verifying ? guidedChecks() : root.run(action);', source)
        self.assertIn('final boolean exactMusic = exactSupported && exactMusicSwitch.isChecked();', source)
        self.assertIn('final boolean exactUll = exactSupported && exactUllSwitch.isChecked();', source)

    def test_exact_volume_note_and_fact(self):
        supported = ['exact_volume_supported=1', 'exact_volume_music_requested=0', 'exact_volume_ull_requested=0',
                     'exact_volume_music_state=original', 'exact_volume_ull_state=original']
        self.assertEqual(self.invoke('exact', '0', '0', *supported), '|Music: off · Low latency games: off')
        self.assertEqual(self.invoke('exact', '1', '0', *supported).split('|')[0],
                         'Exact volume changes selected. Tap Apply selections, then restart.')
        self.assertEqual(self.invoke('exact', '0', '1', *supported).split('|')[0],
                         'Exact volume changes selected. Tap Apply selections, then restart.')
        loaded = ['exact_volume_supported=1', 'exact_volume_music_requested=1', 'exact_volume_ull_requested=0',
                  'exact_volume_music_state=configured', 'exact_volume_ull_state=pending']
        self.assertEqual(self.invoke('exact', '1', '0', *loaded),
                         '|Music: on, loaded · Low latency games: restart needed')
        self.assertEqual(self.invoke('exact', '0', '0', 'exact_volume_supported=0',
                                     'exact_volume_reason=Unknown audio resource manager configuration'),
                         'Not available here: Unknown audio resource manager configuration.|Not available')
        self.assertEqual(self.invoke('exact', '0', '0', 'exact_volume_supported=0'),
                         'Not available here: unknown audio configuration.|Not available')
        # Before the first check nothing is claimed.
        self.assertEqual(self.invoke('exact', '0', '0'), '|Not checked')

    def test_exact_volume_overview_tiles(self):
        key = 'exact_volume_music_state'
        for state, text in (('original', 'Original'), ('configured', 'On · set successfully'),
                            ('pending', 'Waiting for restart'), ('unsupported', 'Not available here'),
                            ('unknown', 'Not verified')):
            self.assertEqual(self.invoke('exacttile', key, 'exact_volume_supported=1', f'{key}={state}'), text)
        self.assertEqual(self.invoke('exacttile', key, 'exact_volume_supported=0', f'{key}=configured'),
                         'Not available here')
        self.assertEqual(self.invoke('exacttile', key), 'Not verified')
        source = (ROOT / 'app/src/main/java/dev/dmgaudio/fix/MainActivity.java').read_text()
        self.assertIn('"Media gain",\n            "Exact volume · music", "Exact volume · games"};', source)
        self.assertIn('setTile(TILE_EXACT_MUSIC, exactVolumeDescription(status, "exact_volume_music_state")', source)
        self.assertIn('setTile(TILE_EXACT_ULL, exactVolumeDescription(status, "exact_volume_ull_state")', source)

    def test_tweaks_page_comes_before_equalizer(self):
        # Asked for by the owner on 2026-12-07: Overview, Tweaks, Equalizer, Diagnostics, Settings.
        source = (ROOT / 'app/src/main/java/dev/dmgaudio/fix/MainActivity.java').read_text()
        self.assertIn('PAGE_NAMES = {"Overview", "Tweaks", "Equalizer", "Diagnostics", "Settings"};', source)
        constants = dict(re.findall(r'private static final int (PAGE_[A-Z]+) = (\d);', source))
        self.assertEqual(constants, {'PAGE_OVERVIEW': '0', 'PAGE_TWEAKS': '1', 'PAGE_EQUALIZER': '2',
                                     'PAGE_DIAGNOSTICS': '3', 'PAGE_SETTINGS': '4'})
        help_block = source.split('PAGE_HELP = {', 1)[1].split('};', 1)[0]
        self.assertLess(help_block.index('saved in the Magisk module'), help_block.index('ten-band Speaker EQ'))
        for page, icon in (('OVERVIEW', 'overview'), ('TWEAKS', 'tweaks'), ('EQUALIZER', 'equalizer'),
                           ('DIAGNOSTICS', 'diagnostics'), ('SETTINGS', 'settings')):
            self.assertIn(f'icons[PAGE_{page}] = R.drawable.ic_nav_{icon};', source)

    def test_media_option_requires_a_known_device_and_backend_support(self):
        # The backend decides per firmware and says so in its status.
        for profile in ['evo', 'dmg', 'unknown', '']:
            for support in ['1', '0', 'unknown', '']:
                self.assertEqual(self.invoke('supported', profile, support),
                                 'true' if profile in ('evo', 'dmg') and support == '1' else 'false')

    def test_media_option_says_what_it_removes_on_each_device(self):
        self.assertIn('−4 dB and −6 dB', self.invoke('mediatext', 'dmg'))
        self.assertIn('about 10 dB below', self.invoke('mediatext', 'dmg'))
        self.assertIn('−10 / −4 / −3 dB', self.invoke('mediatext', 'evo'))
        self.assertNotIn('EVO only', self.invoke('mediatext', 'evo'))

    def test_status_distinguishes_saved_choice_loaded_file_and_restart(self):
        # Without a readback of the DSP nothing is called read; the saved choice shows when it is not loaded.
        for changed in ['bypass', '0 dB']:
            cap = changed[0].upper() + changed[1:]
            cases = [('original', '0', 'Factory|0'), ('original', '1', f'Factory · {changed} saved, not loaded|0'),
                     ('configured', '1', f'{cap} · set successfully|1'),
                     ('configured', '0', f'{cap} · set successfully · factory saved, not loaded|1'),
                     ('pending', '1', f'{cap} · Restart required|2'), ('pending', '0', 'Factory · Restart required|2'),
                     ('unknown', '1', 'Not verified|0'), ('unknown', '0', 'Not verified|0')]
            for state, enabled, expected in cases:
                with self.subTest(changed=changed, state=state, enabled=enabled):
                    self.assertEqual(self.invoke('description', state, enabled, changed), expected)

    def test_active_needs_a_readback_that_agrees_with_the_loaded_file(self):
        cases = [
            ('configured', 'ACTIVE', '', 'Bypass · read from DSP|1'),
            ('configured', 'ACTIVE', 'partial', 'Bypass · part read from DSP|1'),
            ('original', 'FACTORY', '', 'Factory · read from DSP · bypass saved, not loaded|0'),
            ('original', 'FACTORY', 'partial', 'Factory · part read from DSP · bypass saved, not loaded|0'),
            # A readback that contradicts the loaded file is never shown as read and asks for attention.
            ('configured', 'FACTORY', '', 'Bypass · set, but the DSP disagrees|2'),
            ('original', 'ACTIVE', '', 'Factory · set, but the DSP disagrees|2'),
            # A restart pending or an unknown file outranks any earlier readback.
            ('pending', 'ACTIVE', '', 'Bypass · Restart required|2'),
            ('unknown', 'ACTIVE', '', 'Not verified|0'),
        ]
        for state, reading, partial, expected in cases:
            with self.subTest(state=state, reading=reading, partial=partial):
                self.assertEqual(self.invoke('description', state, '1', 'bypass', reading, partial), expected)

    def test_sample_note_says_where_the_tune_plays_and_when_android_chose_another_path(self):
        # path sent to (0 Primary, 1 ULL, 2 Media), the route title, the line beside the button
        for path, title, note in [
                ('0', 'Primary · EQ supported', 'Playing on Primary.'),
                # The app's silent sound stream holds Primary open beside the sample.
                ('1', 'Primary + ULL1 · EQ supported', 'Playing on ULL1.'),
                ('1', 'ULL2 · EQ supported', 'Playing on ULL2.'),
                ('2', 'Primary + Media · EQ supported', 'Playing on Media.'),
                ('1', 'Primary · EQ supported', 'ULL was not given to the app here; playing on Primary.'),
                ('2', 'Primary + ULL1 · EQ supported', 'Media was not given to the app here; playing on Primary + ULL1.')]:
            self.assertEqual(self.invoke('samplenote', path, title), note)

    def test_saved_tweaks_a_restart_cannot_load_ask_for_apply_not_restart(self):
        # Seen on a Pocket DMG: the configured module was removed in Magisk and the stock starter
        # module installed, and the app asked for a restart after every restart.
        for restart, flag, expected in [('1', '1', 'true'), ('1', '0', 'false'), ('0', '1', 'false'), ('1', '-', 'false')]:
            self.assertEqual(self.invoke('notloaded', restart, flag, 'enabled').split('|')[0], expected)
        for module, cause in [('enabled', 'does not hold your saved tweaks'), ('absent', 'is missing'),
                              ('disabled', 'switched off or marked for removal'), ('conflict', 'Another module')]:
            reason = self.invoke('notloaded', '1', '1', module).split('|')[1]
            self.assertIn(cause, reason)
            self.assertIn('Press Apply selections', reason)
            self.assertNotIn('Restart required', reason)


    def test_overview_box_has_one_button_that_is_the_next_step(self):
        box = lambda *values: self.invoke('box', *values).split('|')
        # root supported magisk module_current reboot_required saved_not_loaded mounted desired
        # Nothing owed: Refresh.
        self.assertEqual(box('1', '1', '1', '1', '0', '0', '5', '5')[0], 'inspect')
        self.assertEqual(box('1', '1', '1', '-', '0', '-', '0', '0')[0], 'inspect')
        # Applied, restart owed: the same box restarts.
        self.assertEqual(box('1', '1', '1', '1', '1', '0', '0', '5')[0], 'reboot')
        self.assertEqual(box('1', '1', '1', '-', '1', '0', '0', '5')[0], 'reboot')
        # The module does not hold the saved tweaks: apply again, never a restart that cannot help.
        self.assertEqual(box('1', '1', '1', '1', '1', '1', '0', '5')[0], 'apply')
        # After an update, whether or not the files differ as well: Apply and restart, and the update is the reason.
        self.assertEqual(box('1', '1', '1', '0', '0', '0', '5', '5')[0], 'apply_restart')
        self.assertEqual(box('1', '1', '1', '0', '1', '1', '31', '63')[0], 'apply_restart')
        self.assertEqual(box('1', '1', '1', '0', '1', '0', '31', '63')[0], 'apply_restart')
        # Without root, support or Magisk the button cannot apply; without root it cannot restart either.
        self.assertEqual(box('0', '1', '1', '0', '1', '1', '0', '5')[0], 'inspect')
        self.assertEqual(box('1', '0', '1', '0', '1', '1', '0', '5')[0], 'inspect')
        self.assertEqual(box('1', '1', '0', '0', '1', '1', '0', '5')[0], 'inspect')
        self.assertEqual(box('1', '0', '1', '1', '1', '0', '0', '5')[0], 'reboot')
        self.assertEqual(box('-', '-', '-', '-', '-', '-', '-', '-')[0], 'inspect')
        # The reason names the 0.8.1 calibration change only where it is the cause.
        pop = 'Exact volume for low latency games now also loads a speaker calibration'
        self.assertIn(pop, box('1', '1', '1', '0', '1', '1', '31', '63')[1])
        self.assertIn(pop, box('1', '1', '1', '0', '1', '1', '0', '32')[1])
        for mounted, desired in (('31', '31'), ('63', '63'), ('63', '31'), ('unknown', '63'), ('-', '-'), ('5', 'unknown')):
            reason = box('1', '1', '1', '0', '0', '0', mounted, desired)[1]
            self.assertNotIn(pop, reason)
            self.assertIn('a restart alone does not load them', reason)
            self.assertIn('Apply and restart writes your saved choices again', reason)
        self.assertNotIn('starter', box('1', '1', '1', '0', '1', '1', '31', '63')[1])

    def test_default_off_saved_selection_and_unsaved_rotation_drafts(self):
        self.assertEqual(self.invoke('lifecycle'), 'lifecycle passed')

    def test_restart_restore_retries_only_when_nothing_ran_or_changed(self):
        # exit code, timed out, backend output -> retry?, recorded outcome, needs attention?
        cases = [
            (0, 0, 'eq_supported=1|eq_enabled=1|eq_boot_restore=applied|success=1', 'false applied false'),
            (0, 0, 'eq_supported=1|eq_boot_restore=already_decided|success=1', 'false already_decided false'),
            (0, 0, 'eq_boot_restore=nothing_saved|success=1', 'false nothing_saved false'),
            (1, 0, 'eq_supported=1|eq_boot_restore=retry|error=Disable Ayaneo Equalizer|success=0', 'true not_ready true'),
            (1, 0, 'eq_supported=1|eq_boot_restore=failed|error=Unrecognized|success=0', 'false failed true'),
            (1, 0, 'eq_supported=0|eq_status=unsupported|error=Unknown firmware|success=0', 'false unsupported true'),
            (1, 0, 'operation_busy=1|error=operation_busy|success=0', 'true busy true'),
            # su refused or absent: the backend script never reported anything.
            (127, 0, 'error=Could not start the root backend. Magisk root is required.', 'true root_unavailable true'),
            (13, 0, 'Permission denied', 'true root_unavailable true'),
            (1, 0, '', 'true root_unavailable true'),
            # A timeout or an interrupted run may have started writing: never repeat it.
            (124, 1, 'eq_supported=1|error=The operation timed out.', 'false timed_out true'),
            (124, 1, '', 'false timed_out true'),
            (130, 0, 'error=The operation was interrupted.', 'false failed true'),
            # A backend that died after starting, without a verdict, is not retried.
            (1, 0, 'eq_supported=1|eq_enabled=0', 'false failed true'),
        ]
        for code, timed_out, output, expected in cases:
            with self.subTest(output=output, code=code):
                self.assertEqual(self.invoke('boot', str(code), str(timed_out), output), expected + ' true')

    def test_readonly_and_recovery_operations_extract_no_calibration_assets(self):
        minimal = ['dmgaudio.sh', 'factory_dsp_profiles.sh', 'config/audio_policy_volumes.original.xml']
        # The two start-up scripts let the report say whether the applied module is from an older build.
        scripts = ['module/post-fs-data.sh', 'module/service.sh']
        for action in ['restore', 'reboot', 'remove-all']:
            self.assertEqual(self.invoke('assets', 'dmgaudio.sh', action).splitlines(), minimal + scripts)
        # 2026-12-22: a check also gets the payload's list of checksums (text, no calibration), so the report
        # can say whether the DMG's strip pictures in the module are this build's. Nothing else, and only a check.
        self.assertEqual(self.invoke('assets', 'dmgaudio.sh', 'inspect').splitlines(), minimal + scripts + ['SHA256SUMS'])
        self.assertEqual(self.invoke('assets', 'dmgaudio.sh', 'verify').splitlines(), minimal + ['probe.dex'] + scripts)

    def test_live_eq_extraction_keeps_manifest_and_new_profile_dependency(self):
        for action in ['inspect', 'set-v2 1 auto 0 0 0 0 0 0 0 0 0 0 0', 'stop', 'boot-restore']:
            self.assertEqual(self.invoke('assets', 'system_eq.sh', action).splitlines(), [
                'system_eq.sh', 'dmgaudio.sh', 'system-eq-native', 'factory_dsp_profiles.sh',
                'SHA256SUMS', 'config/audio_policy_volumes.original.xml'])

    def test_apply_collector_and_nonexact_commands_keep_full_payload(self):
        for script, action in [('dmgaudio.sh', "apply 0 0 off 0 0 0 0 0 0 recommended '' 0 0"),
                               ('collect_compatibility.sh', "'/tmp/report'"),
                               ('dmgaudio.sh', 'inspect extra'), ('unknown.sh', 'inspect')]:
            self.assertEqual(self.invoke('assets', script, action), 'FULL_PAYLOAD')


if __name__ == '__main__':
    unittest.main()
