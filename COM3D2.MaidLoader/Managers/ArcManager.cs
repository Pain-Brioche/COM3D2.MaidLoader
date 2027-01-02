using System.Collections.Generic;
using System;
using System.IO;
using System.Diagnostics;
using BepInEx.Logging;
using CM3D2.Toolkit.Guest4168Branch.Arc;
using CM3D2.Toolkit.Guest4168Branch.Arc.Entry;
using CM3D2.Toolkit.Guest4168Branch.Arc.FilePointer;
using HarmonyLib;
using ShortStartLoader;
using System.Threading.Tasks;
using System.Reflection.Emit;

namespace COM3D2.MaidLoader
{
    internal static class ArcManager
    {
        private static ManualLogSource logger = MaidLoader.logger;
        private static Harmony harmony;
        private static Harmony harmonySSL;
        private static readonly string dummyArc = Path.Combine(BepInEx.Paths.CachePath, "MaidLoader.arc");
        private static Task<List<string>> buildArc;

        internal static void Init(Task<string[]> files, string dedicatedFolder)
        {
            string prefix = dedicatedFolder == null ? null : Path.GetFullPath(dedicatedFolder) + Path.DirectorySeparatorChar;
            bool loadKS = MaidLoader.loadScripts.Value;
            bool loadSounds = MaidLoader.loadSounds.Value;
            bool loadArc = MaidLoader.loadArc.Value;
            buildArc = files.ContinueWith(scan => PrepareArchives(scan.Result, prefix, loadKS, loadSounds, loadArc));

            // Install the hooks on the main thread before GameUty starts mounting archives.
            if (MaidLoader.SSL)
                harmonySSL = Harmony.CreateAndPatchAll(typeof(SSLPatcher));
            harmony = Harmony.CreateAndPatchAll(typeof(Patchers));
        }

        private static List<string> PrepareArchives(string[] files, string prefix, bool loadKS, bool loadSounds, bool loadArc)
        {
            Stopwatch timer = Stopwatch.StartNew();
            var archives = new List<string>();
            var scriptsAndSounds = new List<string>();
            foreach (string path in files)
            {
                if (loadArc && path.EndsWith(".arc", StringComparison.OrdinalIgnoreCase))
                {
                    archives.Add(path);
                    logger.LogDebug(path);
                }
                else if ((loadKS && path.EndsWith(".ks", StringComparison.OrdinalIgnoreCase)) ||
                         (loadSounds && path.EndsWith(".ogg", StringComparison.OrdinalIgnoreCase)))
                {
                    if (prefix != null && !Path.GetFullPath(path).StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
                        continue;

                    scriptsAndSounds.Add(path);
                    logger.LogDebug(path);
                }
            }
            logger.LogInfo($"Selected {scriptsAndSounds.Count} .ks/.ogg and {archives.Count} .arc in {timer.ElapsedMilliseconds}ms.");

            // Append the generated archive last, and only if this run actually created it.
            if (scriptsAndSounds.Count > 0)
            {
                try
                {
                    BuildArc(scriptsAndSounds);
                    archives.Add(dummyArc);
                }
                catch (Exception error)
                {
                    logger.LogError($"Failed to create {dummyArc}: {error}");
                }
            }
            return archives;
        }

        private static void BuildArc(List<string> files)
        {
            ArcFileSystem arc = new();
            foreach (string file in files)
            {
                string fileName = Path.GetFileName(file);
                ArcFileEntry arcFile = !arc.FileExists(file) ? arc.CreateFile(fileName) : arc.GetFile(file);
                arcFile.Pointer = new WindowsFilePointer(file);
            }

            using (FileStream stream = File.Create(dummyArc))
                arc.Save(stream);
            arc.Clear();
        }

        private static void LoadArc()
        {
            if (!MaidLoader.WaitFor(buildArc, "Mod archives"))
                return;

            foreach (string arc in buildArc.Result)
            {
                FileSystemArchive gameFileSystem = GameUty.FileSystem as FileSystemArchive;
                gameFileSystem.AddArchive(arc);
                logger.LogInfo($"■■■■■■■ [{Path.GetFileName(arc)}] Loaded.");
                GameUty.loadArchiveList.Add(Path.GetFileNameWithoutExtension(arc).ToLower());
            }
        }

        internal class Patchers
        {
            // Add intructions to load the custom .arc alongside regular .arc
            [HarmonyPatch(typeof(GameUty), nameof(GameUty.UpdateFileSystemPath))]
            [HarmonyTranspiler]
            public static IEnumerable<CodeInstruction> UpdateFileSystemPath_Transpiler(IEnumerable<CodeInstruction> instructions)
            {
                //Initial checkpoint puts us where we want
                var checkpoint = new CodeMatcher(instructions)
                    .MatchForward(true,
                        new CodeMatch(l => l.opcode == OpCodes.Ldstr && (l.operand as string).Equals("parts2"))
                    );

                //Inject our method call~
                var result =
                    checkpoint
                    .Advance(3)
                    .Insert(new CodeInstruction(OpCodes.Call, AccessTools.Method(typeof(ArcManager), "LoadArc")))
                    .InstructionEnumeration();

                return result;
            }
            
            
            // Same thing for the English release
            [HarmonyPatch(typeof(GameUty), nameof(GameUty.UpdateFileSystemPathToNewProduct))]
            [HarmonyTranspiler]
            public static IEnumerable<CodeInstruction> UpdateFileSystemPathToNewProduct_Transpiler(IEnumerable<CodeInstruction> instructions)
            {
                //Initial checkpoint puts us where we want
                var checkpoint = new CodeMatcher(instructions)
                    .MatchForward(true,
                        new CodeMatch(l => l.opcode == OpCodes.Ldstr && (l.operand as string).Equals("parts-en2"))
                    );

                //Inject our method call~
                var result =
                    checkpoint
                    .Advance(3)
                    .Insert(new CodeInstruction(OpCodes.Call, AccessTools.Method(typeof(ArcManager), "LoadArc")))
                    .InstructionEnumeration();

                return result;
            }            
        }

        internal class SSLPatcher
        {
            // Still the same thing for ShortStartLoader this time
            [HarmonyPatch(typeof(StartupOptimize), nameof(StartupOptimize.UpdateFileSystemPath))]
            [HarmonyTranspiler]
            public static IEnumerable<CodeInstruction> UpdateFileSystemPathSSL_Transpiler(IEnumerable<CodeInstruction> instructions)
            {
                var checkpoint = new CodeMatcher(instructions)
                    .MatchForward(true,
                        new CodeMatch(l => l.opcode == OpCodes.Ldstr && (l.operand as string).Equals("parts2"))
                    );

                var result =
                    checkpoint
                    .Advance(3)
                    .Insert(new CodeInstruction(OpCodes.Call, AccessTools.Method(typeof(ArcManager), "LoadArc")))
                    .InstructionEnumeration();

                return result;
            }
        }
    }
}
