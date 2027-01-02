using BepInEx.Logging;
using HarmonyLib;
using System.IO;
using System.Collections.Generic;
using System.Linq;
using System.Threading.Tasks;
using System.Diagnostics;

namespace COM3D2.MaidLoader
{
    //Look into MaidLoader.QuickMod before GameUty.FileSystemMod before GameUty.FileSystem
    internal static class ModPriority
    {
        private static ManualLogSource logger = MaidLoader.logger;
        private static Harmony harmony;
        internal static string[] modCache;
        private static HashSet<string> isExistentFileCache = new();
        private static HashSet<string> isExistentFileQuickModCache = new();
        private static Task buildCacheTask;

        internal static void Init(Task<string[]> files)
        {
            buildCacheTask = files.ContinueWith(scan => IndexModFiles(scan.Result));
            harmony = Harmony.CreateAndPatchAll(typeof(ModPriority));
        }

        internal static void BuildModCache()
        {
            // RefreshMod needs a fresh snapshot after files have been added or removed.
            IndexModFiles(MaidLoader.ScanModFiles(MaidLoader.ModPath));
        }

        private static void IndexModFiles(string[] files)
        {
            logger.LogInfo("Building Mod cache");
            Stopwatch timer = Stopwatch.StartNew();
            var names = new HashSet<string>(files.Select(path => Path.GetFileName(path).ToLower()));
            modCache = files;
            isExistentFileCache = names;
            logger.LogInfo($"Mod Cache built in: {timer.ElapsedMilliseconds}ms");
            logger.LogInfo($"{names.Count:N0} Entries.");
        }

        internal static void BuildQuickModCache()
        {
            logger.LogInfo("Building QuickMod Cache");
            string quickModFolder = MaidLoader.quickMod.GetQuickModFolderPath();

            isExistentFileQuickModCache = new(Directory.GetFiles(quickModFolder, "*.*", SearchOption.AllDirectories).Select(x => Path.GetFileName(x).ToLower()).Distinct());
        }


        [HarmonyPatch(typeof(Product), nameof(Product.Initialize))]
        [HarmonyPrefix]
        public static void Initialize_Prefix()
        {
            if (!MaidLoader.WaitFor(buildCacheTask, "Mod cache"))
                modCache = new string[0];
        }

        /// <summary>
        /// Checks if the file exists in QuickMod before FileSystemMod before FileSystem.
        /// </summary>
        [HarmonyPatch(typeof(FileSystemArchive), nameof(FileSystemArchive.IsExistentFile))]
        [HarmonyPrefix]
        public static bool IsExistentFile_Prefix(string file_name, ref bool __result)
        {
            if (string.IsNullOrEmpty(file_name)) { return true; }

            string file = file_name.ToLower();
            if (isExistentFileQuickModCache.Contains(file) || isExistentFileCache.Contains(file))
            {
                __result = true;
                return false;
            }

            return true;
        }

        /// <summary>
        /// Load a file by name from QuickMod before FileSystemMod before FileSystem.
        /// </summary>
        [HarmonyPatch(typeof(FileSystemArchive), nameof(FileSystemArchive.FileOpen))]
        [HarmonyPrefix]
        public static bool FileOpen_Prefix(string file_name, ref AFileBase __result)
        {
            string file = Path.GetFileName(file_name).ToLower();
            if (MaidLoader.useQuickMod.Value && isExistentFileQuickModCache.Contains(file))
            {
                __result = MaidLoader.quickMod.qmFileSystem.FileOpen(file);
                return false;                
            }

            if (GameUty.FileSystemMod != null && isExistentFileCache.Contains(file))
            {
                __result =  GameUty.FileSystemMod.FileOpen(file_name);
                return false;
            }            
            return true;
        }
    }
}
