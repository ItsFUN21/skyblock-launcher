#include <windows.h>
#include <cstdio>
#include <cstdint>
#include <cstring>
#include <string>

// --- Прокси для настоящего C:\Windows\System32\xinput9_1_0.dll ---
static HMODULE g_realXInput = nullptr;

using FnXInputGetState = DWORD(WINAPI*)(DWORD, void*);
using FnXInputSetState = DWORD(WINAPI*)(DWORD, void*);
using FnXInputGetCapabilities = DWORD(WINAPI*)(DWORD, DWORD, void*);
using FnXInputGetDSoundAudioDeviceGuids = DWORD(WINAPI*)(DWORD, void*, void*);
using FnXInputEnable = void(WINAPI*)(BOOL);

static FnXInputGetState pXInputGetState = nullptr;
static FnXInputSetState pXInputSetState = nullptr;
static FnXInputGetCapabilities pXInputGetCapabilities = nullptr;
static FnXInputGetDSoundAudioDeviceGuids pXInputGetDSoundAudioDeviceGuids = nullptr;
static FnXInputEnable pXInputEnable = nullptr;

static void EnsureRealXInput() {
    if (g_realXInput) return;
    wchar_t sysDir[MAX_PATH] = {};
    GetSystemDirectoryW(sysDir, MAX_PATH);
    std::wstring path = std::wstring(sysDir) + L"\\xinput9_1_0.dll";
    g_realXInput = LoadLibraryW(path.c_str());
    if (!g_realXInput) return;
    pXInputGetState = reinterpret_cast<FnXInputGetState>(GetProcAddress(g_realXInput, "XInputGetState"));
    pXInputSetState = reinterpret_cast<FnXInputSetState>(GetProcAddress(g_realXInput, "XInputSetState"));
    pXInputGetCapabilities = reinterpret_cast<FnXInputGetCapabilities>(GetProcAddress(g_realXInput, "XInputGetCapabilities"));
    pXInputGetDSoundAudioDeviceGuids = reinterpret_cast<FnXInputGetDSoundAudioDeviceGuids>(GetProcAddress(g_realXInput, "XInputGetDSoundAudioDeviceGuids"));
    pXInputEnable = reinterpret_cast<FnXInputEnable>(GetProcAddress(g_realXInput, "XInputEnable"));
}

extern "C" {
    DWORD WINAPI Proxy_XInputGetState(DWORD idx, void* state) {
        EnsureRealXInput();
        return pXInputGetState ? pXInputGetState(idx, state) : ERROR_DEVICE_NOT_CONNECTED;
    }
    DWORD WINAPI Proxy_XInputSetState(DWORD idx, void* vib) {
        EnsureRealXInput();
        return pXInputSetState ? pXInputSetState(idx, vib) : ERROR_DEVICE_NOT_CONNECTED;
    }
    DWORD WINAPI Proxy_XInputGetCapabilities(DWORD idx, DWORD flags, void* caps) {
        EnsureRealXInput();
        return pXInputGetCapabilities ? pXInputGetCapabilities(idx, flags, caps) : ERROR_DEVICE_NOT_CONNECTED;
    }
    DWORD WINAPI Proxy_XInputGetDSoundAudioDeviceGuids(DWORD idx, void* r, void* c) {
        EnsureRealXInput();
        return pXInputGetDSoundAudioDeviceGuids ? pXInputGetDSoundAudioDeviceGuids(idx, r, c) : ERROR_DEVICE_NOT_CONNECTED;
    }
    void WINAPI Proxy_XInputEnable(BOOL enable) {
        EnsureRealXInput();
        if (pXInputEnable) pXInputEnable(enable);
    }
}

// --- Лог ---
static std::wstring GetGameDir() {
    wchar_t exePath[MAX_PATH] = {};
    GetModuleFileNameW(nullptr, exePath, MAX_PATH);
    std::wstring dir(exePath);
    size_t pos = dir.find_last_of(L"\\/");
    return (pos != std::wstring::npos) ? dir.substr(0, pos) : L".";
}

static void WriteLog(const char* line) {
    std::wstring logPath = GetGameDir() + L"\\skyblock_bridge.log";
    FILE* f = _wfopen(logPath.c_str(), L"a");
    if (f) {
        fprintf(f, "%s\n", line);
        fclose(f);
    }
}

// --- Совместимая с MSVC 64-bit структура std::wstring (32 байта) ---
struct MsvcWString {
    union {
        wchar_t buf[8];
        const wchar_t* ptr;
    };
    uint64_t size;
    uint64_t res;
};

// --- RVA адресов из Minecraft.Client.pdb ---
constexpr uintptr_t RVA_VTABLE_INTRO          = 0x703248;
constexpr uintptr_t RVA_VTABLE_SAVEMESSAGE    = 0x7051f0;
constexpr uintptr_t RVA_VTABLE_MAINMENU       = 0x704168;
constexpr uintptr_t RVA_VTABLE_LOADORJOIN     = 0x703f18;
constexpr uintptr_t RVA_VTABLE_LOADMENU       = 0x703a80;
constexpr size_t    VTABLE_SLOT_TICK          = 11; // +0x58

constexpr uintptr_t RVA_INTRO_ANIM_END        = 0x1cd950;
constexpr uintptr_t RVA_SAVEMSG_HANDLEPRESS   = 0x1f20f0;
constexpr uintptr_t RVA_MAINMENU_RUNPLAYGAME  = 0x1e9250;
constexpr uintptr_t RVA_LOADORJOIN_LOADDISK   = 0x1e49e0;
constexpr uintptr_t RVA_LOADMENU_LAUNCHGAME   = 0x1dc640;

constexpr uintptr_t RVA_APP_GLOBAL            = 0x8afff0;
constexpr uintptr_t RVA_HOST_SETTINGS         = 0x8b04d0; // app.m_uiGameHostSettings
constexpr uintptr_t RVA_APP_FLAG_018E         = 0x8b018e; // флаг, проверяемый в LoadSaveFromDisk +0x39b
constexpr uintptr_t RVA_SET_GAME_HOST_OPTION  = 0x0e7e00;
constexpr uintptr_t RVA_LOADDISK_GAMETYPE_MOV = 0x1e4d85; // mov rax, [GameType::CREATIVE]

using FnTick              = void(__fastcall*)(void* self);
using FnVoidSelf          = void(__fastcall*)(void* self);
using FnHandlePress       = void(__fastcall*)(void* self, double controlId, double childId);
using FnRunPlayGame       = void(__fastcall*)(void* self, int iPad);
using FnLoadFromDisk      = void(__fastcall*)(void* self, const MsvcWString* path, int arg3);
using FnSetGameHostOption = void(__fastcall*)(void* appThis, uint32_t* hostSettings, int option, uint32_t value);

static uintptr_t g_base = 0;
static FnTick g_origIntroTick      = nullptr;
static FnTick g_origSaveMsgTick    = nullptr;
static FnTick g_origMainMenuTick   = nullptr;
static FnTick g_origLoadOrJoinTick = nullptr;
static FnTick g_origLoadMenuTick   = nullptr;

static std::wstring g_autoLoadWorld;
static bool g_autoExit = false;

static bool g_skippedIntro    = false;
static bool g_skippedSaveMsg  = false;
static int  g_introTicks      = 0;
static int  g_saveMsgTicks    = 0;

static int  g_mainMenuTicks   = 0;
static bool g_sentPlayGame    = false;

static int  g_loadOrJoinTicks = 0;
static bool g_sentLoadDisk    = false;

static int  g_loadMenuTicks   = 0;
static bool g_launchedWorld   = false;
static uint64_t g_launchTimeMs = 0;

// Переключает LoadSaveFromDisk с GameType::CREATIVE (0x8ac868) на GameType::SURVIVAL (0x8ac860)
static bool PatchLoadSaveToSurvival() {
    uint8_t* addr = reinterpret_cast<uint8_t*>(g_base + RVA_LOADDISK_GAMETYPE_MOV);
    const uint8_t origSig[12] = {
        0x48, 0x8b, 0x05, 0xdc, 0x7a, 0x6c, 0x00, // mov rax, [GameType::CREATIVE]
        0x8b, 0x08,                               // mov ecx, [rax]
        0x83, 0xe1, 0x03                          // and ecx, 3
    };
    const uint8_t patchedSig[12] = {
        0x48, 0x8b, 0x05, 0xd4, 0x7a, 0x6c, 0x00, // mov rax, [GameType::SURVIVAL]
        0x8b, 0x08,
        0x83, 0xe1, 0x03
    };
    if (std::memcmp(addr, patchedSig, sizeof(patchedSig)) == 0) {
        return true;
    }
    if (std::memcmp(addr, origSig, sizeof(origSig)) != 0) {
        return false;
    }
    DWORD oldProt = 0;
    if (!VirtualProtect(addr, sizeof(origSig), PAGE_EXECUTE_READWRITE, &oldProt)) {
        return false;
    }
    addr[3] = 0xd4;
    FlushInstructionCache(GetCurrentProcess(), addr, sizeof(origSig));
    VirtualProtect(addr, sizeof(origSig), oldProt, &oldProt);
    return true;
}

static void ConfigureSkyblockHostOptions() {
    void* appThis = reinterpret_cast<void*>(g_base + RVA_APP_GLOBAL);
    uint32_t* hostSettings = reinterpret_cast<uint32_t*>(g_base + RVA_HOST_SETTINGS);
    auto setOpt = reinterpret_cast<FnSetGameHostOption>(g_base + RVA_SET_GAME_HOST_OPTION);

    uint32_t before = *hostSettings;
    uint8_t flag018e = *reinterpret_cast<uint8_t*>(g_base + RVA_APP_FLAG_018E);

    setOpt(appThis, hostSettings, 0,  2); // Difficulty = Normal (0=Peaceful, 1=Easy, 2=Normal, 3=Hard)
    setOpt(appThis, hostSettings, 3,  1); // FriendsOfFriends = ON
    setOpt(appThis, hostSettings, 4,  1); // Gamertags = ON
    setOpt(appThis, hostSettings, 6,  0); // GameType = Survival
    setOpt(appThis, hostSettings, 10, 0); // HasBeenInCreative = OFF
    setOpt(appThis, hostSettings, 11, 1); // PvP = ON
    setOpt(appThis, hostSettings, 12, 1); // TrustPlayers = ON
    setOpt(appThis, hostSettings, 13, 1); // TNT Explodes = ON
    setOpt(appThis, hostSettings, 14, 1); // Fire Spreads = ON

    char buf[192];
    snprintf(buf, sizeof(buf), "[SkyblockBridge] HostSettings: 0x%08X -> 0x%08X (flag_018e=%u)",
             before, *hostSettings, (unsigned)flag018e);
    WriteLog(buf);
}

static void __fastcall Hook_Intro_Tick(void* self) {
    g_origIntroTick(self);
    if (!g_skippedIntro) {
        g_introTicks++;
        if (g_introTicks >= 2) {
            g_skippedIntro = true;
            WriteLog("[SkyblockBridge] Skipping UIScene_Intro");
            auto fn = reinterpret_cast<FnVoidSelf>(g_base + RVA_INTRO_ANIM_END);
            fn(self);
        }
    }
}

static void __fastcall Hook_SaveMsg_Tick(void* self) {
    g_origSaveMsgTick(self);
    if (!g_skippedSaveMsg) {
        g_saveMsgTicks++;
        if (g_saveMsgTicks >= 2) {
            g_skippedSaveMsg = true;
            WriteLog("[SkyblockBridge] Skipping UIScene_SaveMessage");
            auto fn = reinterpret_cast<FnHandlePress>(g_base + RVA_SAVEMSG_HANDLEPRESS);
            fn(self, 0.0, 0.0);
        }
    }
}

static void __fastcall Hook_MainMenu_Tick(void* self) {
    g_origMainMenuTick(self);

    if (g_autoExit && g_launchedWorld && (GetTickCount64() - g_launchTimeMs > 4000)) {
        WriteLog("[SkyblockBridge] Returned to MainMenu after world -> ExitProcess(0)");
        ExitProcess(0);
    }

    if (!g_autoLoadWorld.empty() && !g_sentPlayGame) {
        g_mainMenuTicks++;
        if (g_mainMenuTicks >= 5) {
            g_sentPlayGame = true;
            WriteLog("[SkyblockBridge] Calling UIScene_MainMenu::RunPlayGame(0)");
            auto fn = reinterpret_cast<FnRunPlayGame>(g_base + RVA_MAINMENU_RUNPLAYGAME);
            fn(self, 0);
        }
    }
}

static void __fastcall Hook_LoadOrJoin_Tick(void* self) {
    g_origLoadOrJoinTick(self);

    if (!g_autoLoadWorld.empty() && !g_sentLoadDisk) {
        g_loadOrJoinTicks++;
        if (g_loadOrJoinTicks >= 10) {
            g_sentLoadDisk = true;
            g_launchedWorld = true;
            g_launchTimeMs = GetTickCount64();

            ConfigureSkyblockHostOptions();

            std::wstring fullPath = GetGameDir() + L"\\Windows64\\GameHDD\\" + g_autoLoadWorld + L"\\saveData.ms";
            MsvcWString ws{};
            ws.ptr = fullPath.c_str();
            ws.size = fullPath.size();
            ws.res = fullPath.size() | 15;

            char buf[512];
            snprintf(buf, sizeof(buf), "[SkyblockBridge] Calling LoadSaveFromDisk(%ls)", fullPath.c_str());
            WriteLog(buf);

            auto fn = reinterpret_cast<FnLoadFromDisk>(g_base + RVA_LOADORJOIN_LOADDISK);
            fn(self, &ws, 0);
        }
    }
}

static void __fastcall Hook_LoadMenu_Tick(void* self) {
    g_origLoadMenuTick(self);

    if (!g_autoLoadWorld.empty() && !g_launchedWorld) {
        g_loadMenuTicks++;
        if (g_loadMenuTicks >= 5) {
            g_launchedWorld = true;
            g_launchTimeMs = GetTickCount64();
            WriteLog("[SkyblockBridge] Calling UIScene_LoadMenu::LaunchGame()");
            auto fn = reinterpret_cast<FnVoidSelf>(g_base + RVA_LOADMENU_LAUNCHGAME);
            fn(self);
        }
    }
}

static bool PatchVtableSlot(uintptr_t vtableRva, size_t slot, void* newFn, void** outOrig) {
    void** vtable = reinterpret_cast<void**>(g_base + vtableRva);
    DWORD oldProt = 0;
    if (!VirtualProtect(&vtable[slot], sizeof(void*), PAGE_READWRITE, &oldProt)) {
        return false;
    }
    *outOrig = vtable[slot];
    vtable[slot] = newFn;
    VirtualProtect(&vtable[slot], sizeof(void*), oldProt, &oldProt);
    return true;
}

static DWORD WINAPI BridgeInitThread(LPVOID) {
    g_base = reinterpret_cast<uintptr_t>(GetModuleHandleW(nullptr));

    wchar_t envBuf[256] = {};
    if (GetEnvironmentVariableW(L"SKYBLOCK_AUTOLOAD", envBuf, 256) > 0) {
        g_autoLoadWorld = envBuf;
    }
    wchar_t exitBuf[16] = {};
    if (GetEnvironmentVariableW(L"SKYBLOCK_AUTOEXIT", exitBuf, 16) > 0) {
        g_autoExit = (exitBuf[0] == L'1');
    }

    char logBuf[256];
    snprintf(logBuf, sizeof(logBuf), "[SkyblockBridge] Init base=0x%llX autoload=%ls autoexit=%d",
             (unsigned long long)g_base,
             g_autoLoadWorld.empty() ? L"(none)" : g_autoLoadWorld.c_str(),
             g_autoExit ? 1 : 0);
    WriteLog(logBuf);

    if (!g_autoLoadWorld.empty() || g_autoExit) {
        bool survOk = PatchLoadSaveToSurvival();
        bool ok0 = PatchVtableSlot(RVA_VTABLE_INTRO,       VTABLE_SLOT_TICK, (void*)&Hook_Intro_Tick,      (void**)&g_origIntroTick);
        bool ok1 = PatchVtableSlot(RVA_VTABLE_SAVEMESSAGE, VTABLE_SLOT_TICK, (void*)&Hook_SaveMsg_Tick,    (void**)&g_origSaveMsgTick);
        bool ok2 = PatchVtableSlot(RVA_VTABLE_MAINMENU,    VTABLE_SLOT_TICK, (void*)&Hook_MainMenu_Tick,   (void**)&g_origMainMenuTick);
        bool ok3 = PatchVtableSlot(RVA_VTABLE_LOADORJOIN,  VTABLE_SLOT_TICK, (void*)&Hook_LoadOrJoin_Tick, (void**)&g_origLoadOrJoinTick);
        bool ok4 = PatchVtableSlot(RVA_VTABLE_LOADMENU,    VTABLE_SLOT_TICK, (void*)&Hook_LoadMenu_Tick,   (void**)&g_origLoadMenuTick);
        snprintf(logBuf, sizeof(logBuf), "[SkyblockBridge] SurvivalPatch=%d Hooks: Intro=%d SaveMsg=%d Main=%d LoadOrJoin=%d Load=%d",
                 survOk, ok0, ok1, ok2, ok3, ok4);
        WriteLog(logBuf);
    }
    return 0;
}

BOOL APIENTRY DllMain(HMODULE hModule, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        DisableThreadLibraryCalls(hModule);
        EnsureRealXInput();
        CreateThread(nullptr, 0, BridgeInitThread, nullptr, 0, nullptr);
    }
    return TRUE;
}
