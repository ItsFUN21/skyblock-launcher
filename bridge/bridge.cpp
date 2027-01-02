#include <windows.h>
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <cstring>
#include <cwchar>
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

constexpr uintptr_t RVA_CSAVEGAME             = 0x881658; // CSaveGame (m_szSaveUniqueName at +0x0C, char[32])
constexpr size_t    OFF_SAVE_UNIQUE_NAME      = 0x0C;

constexpr uintptr_t RVA_APP_GLOBAL            = 0x8afff0;
constexpr uintptr_t RVA_HOST_SETTINGS         = 0x8b04d0; // app.m_uiGameHostSettings
constexpr uintptr_t RVA_APP_FLAG_018E         = 0x8b018e;
constexpr uintptr_t RVA_APP_FLAG_01F8         = 0x8b01f8;
constexpr uintptr_t RVA_SET_GAME_HOST_OPTION  = 0x0e7e00;
constexpr uintptr_t RVA_LOADDISK_GAMETYPE_MOV = 0x1e4d85; // mov rax, [GameType::CREATIVE]

constexpr uintptr_t RVA_PMINECRAFT            = 0x89d500;
constexpr uintptr_t RVA_PLATFORM_NET_MGR      = 0x8834c0; // CGameNetworkManager::s_pPlatformNetworkManager
constexpr uintptr_t RVA_STUB_JOINGAME         = 0x11fe70; // CPlatformNetworkManagerStub::JoinGame
constexpr uintptr_t RVA_MULTIPLAYER_IP        = 0x85f960; // g_Win64MultiplayerIP (char[256])
constexpr uintptr_t RVA_MULTIPLAYER_PORT      = 0x847d98; // g_Win64MultiplayerPort (int32_t)

using FnTick              = void(__fastcall*)(void* self);
using FnVoidSelf          = void(__fastcall*)(void* self);
using FnHandlePress       = void(__fastcall*)(void* self, double controlId, double childId);
using FnRunPlayGame       = void(__fastcall*)(void* self, int iPad);
using FnLoadFromDisk      = void(__fastcall*)(void* self, const MsvcWString* path, int arg3);
using FnSetGameHostOption = void(__fastcall*)(void* appThis, uint32_t* hostSettings, int option, uint32_t value);
using FnStubJoinGame      = int(__fastcall*)(void* platNet, const void* sessionInfo);

static uintptr_t g_base = 0;
static FnTick g_origIntroTick      = nullptr;
static FnTick g_origSaveMsgTick    = nullptr;
static FnTick g_origMainMenuTick   = nullptr;
static FnTick g_origLoadOrJoinTick = nullptr;
static FnTick g_origLoadMenuTick   = nullptr;

static std::wstring g_autoLoadWorld;
static std::wstring g_autoJoinIp;
static int          g_autoJoinPort = 25565;
static std::wstring g_autoJoinName = L"Friend";
static bool         g_autoExit     = false;

static bool g_skippedIntro    = false;
static bool g_skippedSaveMsg  = false;
static int  g_introTicks      = 0;
static int  g_saveMsgTicks    = 0;

static int  g_mainMenuTicks   = 0;
static bool g_sentPlayGame    = false;

static int  g_loadOrJoinTicks = 0;
static bool g_sentAction      = false;

static int      g_loadMenuTicks = 0;
static bool     g_launchedWorld = false;
static uint64_t g_launchTimeMs  = 0;

static std::wstring TrimW(const std::wstring& s) {
    size_t a = s.find_first_not_of(L" \t\r\n");
    if (a == std::wstring::npos) return L"";
    size_t b = s.find_last_not_of(L" \t\r\n");
    return s.substr(a, b - a + 1);
}

static bool ParsePortW(const std::wstring& s, int& outPort) {
    if (s.empty()) return false;
    wchar_t* end = nullptr;
    long val = std::wcstol(s.c_str(), &end, 10);
    if (end != s.c_str() + s.size() || val < 1 || val > 65535) {
        return false;
    }
    outPort = static_cast<int>(val);
    return true;
}

static std::string WStringToAscii(const std::wstring& ws) {
    if (ws.empty()) return "";
    int needed = WideCharToMultiByte(CP_ACP, 0, ws.c_str(), -1, nullptr, 0, nullptr, nullptr);
    if (needed <= 1) return "";
    std::string out(static_cast<size_t>(needed - 1), '\0');
    WideCharToMultiByte(CP_ACP, 0, ws.c_str(), -1, &out[0], needed, nullptr, nullptr);
    return out;
}

// Привязывает CSaveGame::m_szSaveUniqueName к папке мира, чтобы сохранения перезаписывали её
static void SetSaveUniqueName(const std::wstring& folderName) {
    std::string nameAscii = WStringToAscii(folderName);
    char* uniqueBuf = reinterpret_cast<char*>(g_base + RVA_CSAVEGAME + OFF_SAVE_UNIQUE_NAME);
    std::memset(uniqueBuf, 0, 32);
    std::strncpy(uniqueBuf, nameAscii.c_str(), 31);
    char logBuf[128];
    snprintf(logBuf, sizeof(logBuf), "[SkyblockBridge] SetSaveUniqueName(%s)", uniqueBuf);
    WriteLog(logBuf);
}

// Переключает LoadSaveFromDisk с GameType::CREATIVE (0x8ac868) на GameType::SURVIVAL (0x8ac860)
static bool PatchLoadSaveToSurvival() {
    uint8_t* addr = reinterpret_cast<uint8_t*>(g_base + RVA_LOADDISK_GAMETYPE_MOV);
    const uint8_t origSig[12] = {
        0x48, 0x8b, 0x05, 0xdc, 0x7a, 0x6c, 0x00,
        0x8b, 0x08,
        0x83, 0xe1, 0x03
    };
    const uint8_t patchedSig[12] = {
        0x48, 0x8b, 0x05, 0xd4, 0x7a, 0x6c, 0x00,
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

    setOpt(appThis, hostSettings, 0,  2); // Difficulty = Normal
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

static bool AttemptAutoJoin() {
    void* platNet = *reinterpret_cast<void**>(g_base + RVA_PLATFORM_NET_MGR);
    void* pMc     = *reinterpret_cast<void**>(g_base + RVA_PMINECRAFT);
    if (!platNet || !pMc) {
        return false;
    }

    g_sentAction = true;

    std::string ipAscii = WStringToAscii(g_autoJoinIp);
    if (ipAscii.empty() || ipAscii.size() > 64) {
        WriteLog("[SkyblockBridge] Invalid SKYBLOCK_AUTOJOIN IP length");
        return true;
    }

    char* globalIp = reinterpret_cast<char*>(g_base + RVA_MULTIPLAYER_IP);
    std::memset(globalIp, 0, 256);
    std::strncpy(globalIp, ipAscii.c_str(), 255);
    *reinterpret_cast<int32_t*>(g_base + RVA_MULTIPLAYER_PORT) = g_autoJoinPort;

    *reinterpret_cast<uint8_t*>(g_base + RVA_APP_FLAG_018E) = 0;
    *reinterpret_cast<uint32_t*>(g_base + RVA_APP_FLAG_01F8) = 0;
    uint8_t* mcBytes = reinterpret_cast<uint8_t*>(pMc);
    *reinterpret_cast<uint32_t*>(mcBytes + 0x108) = 0;
    *reinterpret_cast<uint64_t*>(mcBytes + 0x10c) = 0;
    *reinterpret_cast<uint64_t*>(mcBytes + 0x114) = 0;

    alignas(16) uint8_t sessionBuf[0x200] = {};
    std::strncpy(reinterpret_cast<char*>(sessionBuf + 0x23), ipAscii.c_str(), 64);
    sessionBuf[0x23 + 64] = '\0';
    *reinterpret_cast<int32_t*>(sessionBuf + 0x64) = g_autoJoinPort;
    wchar_t* hostName = reinterpret_cast<wchar_t*>(sessionBuf + 0x68);
    std::wcsncpy(hostName, g_autoJoinName.c_str(), 31);
    hostName[31] = L'\0';

    char buf[320];
    snprintf(buf, sizeof(buf), "[SkyblockBridge] Calling JoinGame(%s:%d, name=%ls)",
             ipAscii.c_str(), g_autoJoinPort, hostName);
    WriteLog(buf);

    auto fnJoin = reinterpret_cast<FnStubJoinGame>(g_base + RVA_STUB_JOINGAME);
    int ret = fnJoin(platNet, sessionBuf);

    if (ret == 0) {
        g_launchedWorld = true;
        g_launchTimeMs = GetTickCount64();
        WriteLog("[SkyblockBridge] JoinGame OK -> entering friend world");
    } else {
        snprintf(buf, sizeof(buf), "[SkyblockBridge] JoinGame FAILED (ret=%d)", ret);
        WriteLog(buf);
    }
    return true;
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

    bool needPlayMenu = !g_autoJoinIp.empty() || !g_autoLoadWorld.empty();
    if (needPlayMenu && !g_sentPlayGame) {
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

    if (g_sentAction) {
        return;
    }

    if (!g_autoJoinIp.empty()) {
        g_loadOrJoinTicks++;
        if (g_loadOrJoinTicks >= 10) {
            if (!AttemptAutoJoin() && g_loadOrJoinTicks >= 120) {
                g_sentAction = true;
                WriteLog("[SkyblockBridge] AutoJoin timeout: platNet or pMinecraft is null");
            }
        }
        return;
    }

    if (!g_autoLoadWorld.empty()) {
        g_loadOrJoinTicks++;
        if (g_loadOrJoinTicks >= 10) {
            g_sentAction = true;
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

            SetSaveUniqueName(g_autoLoadWorld);
        }
    }
}

static void __fastcall Hook_LoadMenu_Tick(void* self) {
    g_origLoadMenuTick(self);

    if (g_autoJoinIp.empty() && !g_autoLoadWorld.empty() && !g_launchedWorld) {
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

static bool PatchSpawnCall();
static bool PatchVoidFloor();
static bool PatchVoidSky();
static bool PatchVoidDamageY(double thresholdY);
static bool PatchRespawn();

static DWORD WINAPI BridgeInitThread(LPVOID) {
    g_base = reinterpret_cast<uintptr_t>(GetModuleHandleW(nullptr));

    wchar_t envBuf[256] = {};
    if (GetEnvironmentVariableW(L"SKYBLOCK_AUTOLOAD", envBuf, 256) > 0) {
        g_autoLoadWorld = TrimW(envBuf);
    }

    wchar_t joinBuf[256] = {};
    if (GetEnvironmentVariableW(L"SKYBLOCK_AUTOJOIN", joinBuf, 256) > 0) {
        g_autoJoinIp = TrimW(joinBuf);
    }

    wchar_t portBuf[32] = {};
    if (GetEnvironmentVariableW(L"SKYBLOCK_AUTOJOIN_PORT", portBuf, 32) > 0) {
        int parsed = 25565;
        if (ParsePortW(TrimW(portBuf), parsed)) {
            g_autoJoinPort = parsed;
        }
    }

    if (!g_autoJoinIp.empty()) {
        size_t colon = g_autoJoinIp.find(L':');
        if (colon != std::wstring::npos && g_autoJoinIp.find(L':', colon + 1) == std::wstring::npos) {
            int inlinePort = 25565;
            if (ParsePortW(TrimW(g_autoJoinIp.substr(colon + 1)), inlinePort)) {
                g_autoJoinPort = inlinePort;
                g_autoJoinIp = TrimW(g_autoJoinIp.substr(0, colon));
            }
        }
    }

    wchar_t nameBuf[64] = {};
    if (GetEnvironmentVariableW(L"SKYBLOCK_AUTOJOIN_NAME", nameBuf, 64) > 0) {
        std::wstring trimmed = TrimW(nameBuf);
        if (!trimmed.empty()) {
            g_autoJoinName = trimmed;
        }
    }

    wchar_t exitBuf[16] = {};
    if (GetEnvironmentVariableW(L"SKYBLOCK_AUTOEXIT", exitBuf, 16) > 0) {
        g_autoExit = (exitBuf[0] == L'1');
    }

    bool joinMode = !g_autoJoinIp.empty();
    bool loadMode = !joinMode && !g_autoLoadWorld.empty();

    char logBuf[384];
    snprintf(logBuf, sizeof(logBuf),
             "[SkyblockBridge] Init base=0x%llX mode=%s autoload=%ls autojoin=%ls:%d autoexit=%d",
             (unsigned long long)g_base,
             joinMode ? "join" : (loadMode ? "load" : "idle"),
             g_autoLoadWorld.empty() ? L"(none)" : g_autoLoadWorld.c_str(),
             g_autoJoinIp.empty() ? L"(none)" : g_autoJoinIp.c_str(),
             g_autoJoinPort,
             g_autoExit ? 1 : 0);
    WriteLog(logBuf);

    if (joinMode || loadMode || g_autoExit) {
        bool survOk      = loadMode ? PatchLoadSaveToSurvival() : true;
        bool ok0         = PatchVtableSlot(RVA_VTABLE_INTRO,       VTABLE_SLOT_TICK, (void*)&Hook_Intro_Tick,      (void**)&g_origIntroTick);
        bool ok1         = PatchVtableSlot(RVA_VTABLE_SAVEMESSAGE, VTABLE_SLOT_TICK, (void*)&Hook_SaveMsg_Tick,    (void**)&g_origSaveMsgTick);
        bool ok2         = PatchVtableSlot(RVA_VTABLE_MAINMENU,    VTABLE_SLOT_TICK, (void*)&Hook_MainMenu_Tick,   (void**)&g_origMainMenuTick);
        bool ok3         = PatchVtableSlot(RVA_VTABLE_LOADORJOIN,  VTABLE_SLOT_TICK, (void*)&Hook_LoadOrJoin_Tick, (void**)&g_origLoadOrJoinTick);
        bool ok4         = PatchVtableSlot(RVA_VTABLE_LOADMENU,    VTABLE_SLOT_TICK, (void*)&Hook_LoadMenu_Tick,   (void**)&g_origLoadMenuTick);
        bool spawnOk     = PatchSpawnCall();
        bool voidFloorOk = PatchVoidFloor();
        bool voidDmgOk   = PatchVoidDamageY(-16.0);
        bool respawnOk   = PatchRespawn();
        bool voidSkyOk   = PatchVoidSky();
        snprintf(logBuf, sizeof(logBuf),
                 "[SkyblockBridge] SurvivalPatch=%d VoidFloor=%d VoidDmg=%d VoidSky=%d Spawn=%d Respawn=%d Hooks: Intro=%d SaveMsg=%d Main=%d LoadOrJoin=%d Load=%d",
                 survOk, voidFloorOk, voidDmgOk, voidSkyOk, spawnOk, respawnOk, ok0, ok1, ok2, ok3, ok4);
        WriteLog(logBuf);

        snprintf(logBuf, sizeof(logBuf),
                 "[SkyblockBridge] SurvivalPatch=%d VoidFloor=%d VoidDmg=%d Spawn=%d Respawn=%d Hooks: Intro=%d SaveMsg=%d Main=%d LoadOrJoin=%d Load=%d",
                 survOk, voidFloorOk, voidDmgOk, spawnOk, respawnOk, ok0, ok1, ok2, ok3, ok4);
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

// --- Фикс спавна/респавна на Skyblock + настоящий воид ---
constexpr uintptr_t RVA_PLACE_NEW_PLAYER_CALL_VAL = 0x29c9b0 + 0x259; // e8 42 1b 00 00 -> 0x29e750
constexpr uintptr_t RVA_VALIDATE_SPAWN_POS        = 0x29e750;
constexpr uintptr_t RVA_PLAYERLIST_RESPAWN        = 0x2a00e0;

using FnValidateSpawnPos  = void(__fastcall*)(void* playerList, void* playerSharedPtr);
using FnPlayerListRespawn = void*(__fastcall*)(void* playerList, void* retOut, void* playerSharedPtr, int targetDim, uint8_t keepAllData);

static FnValidateSpawnPos  g_origValidateSpawnPos = nullptr;
static FnPlayerListRespawn g_origRespawn            = nullptr;

static uint8_t* AllocNearBase(size_t size) {
    uintptr_t searchStart = (g_base > 0x40000000ULL) ? (g_base - 0x40000000ULL) : 0x10000ULL;
    uintptr_t searchEnd   = g_base + 0x40000000ULL;
    for (uintptr_t addr = searchStart; addr < searchEnd; addr += 0x10000ULL) {
        uint8_t* mem = reinterpret_cast<uint8_t*>(
            VirtualAlloc(reinterpret_cast<void*>(addr), size, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
        if (mem) return mem;
    }
    return nullptr;
}

static bool IsReadablePtr(const void* ptr, size_t len) {
    MEMORY_BASIC_INFORMATION mbi = {};
    if (VirtualQuery(ptr, &mbi, sizeof(mbi)) == 0) return false;
    if (mbi.State != MEM_COMMIT) return false;
    const DWORD readable = PAGE_READONLY | PAGE_READWRITE | PAGE_WRITECOPY |
                           PAGE_EXECUTE_READ | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY;
    if ((mbi.Protect & readable) == 0 || (mbi.Protect & PAGE_GUARD) != 0) return false;
    uintptr_t start = reinterpret_cast<uintptr_t>(ptr);
    uintptr_t regionEnd = reinterpret_cast<uintptr_t>(mbi.BaseAddress) + mbi.RegionSize;
    return (start + len) <= regionEnd;
}

static void ForceIslandSpawnIfNeeded(uint8_t* player, const char* tag, bool forceCenter) {
    if (!player) return;
    int dim = *reinterpret_cast<int*>(player + 0x184);
    if (dim != 0) return;

    double* px = reinterpret_cast<double*>(player + 0x78);
    double* py = reinterpret_cast<double*>(player + 0x80);
    double* pz = reinterpret_cast<double*>(player + 0x88);

    auto absd = [](double v) { return v < 0.0 ? -v : v; };
    bool belowIsland = (*py < 60.0);
    bool nearCenterOffSpot = forceCenter &&
                             (absd(*px - 2.5) <= 20.0 && absd(*pz - 2.5) <= 20.0) &&
                             (absd(*px - 2.5) > 0.8 || absd(*pz - 2.5) > 0.8);

    if (!belowIsland && !nearCenterOffSpot) return;

    const double oldX = *px, oldY = *py, oldZ = *pz;
    const double targetX = 2.5, targetY = 65.0, targetZ = 2.5;

    char buf[192];
    snprintf(buf, sizeof(buf),
             "[SkyblockBridge] %s fix: (%.2f, %.2f, %.2f) -> (%.2f, %.2f, %.2f)",
             tag, oldX, oldY, oldZ, targetX, targetY, targetZ);
    WriteLog(buf);

    *px = targetX;
    *py = targetY;
    *pz = targetZ;

    uintptr_t bbPtr = *reinterpret_cast<uintptr_t*>(player + 0xB8);
    if (bbPtr > 0x10000ULL && bbPtr < 0x7FFFFFFFFFFFULL &&
        IsReadablePtr(reinterpret_cast<const void*>(bbPtr), 6 * sizeof(double))) {
        double* bb = reinterpret_cast<double*>(bbPtr);
        double dx = targetX - oldX, dy = targetY - oldY, dz = targetZ - oldZ;
        bool looksLikeBox = (bb[3] >= bb[0] && bb[4] >= bb[1] && bb[5] >= bb[2] &&
                             (bb[3] - bb[0]) < 10.0 && (bb[5] - bb[2]) < 10.0);
        if (looksLikeBox) {
            bb[0] += dx; bb[1] += dy; bb[2] += dz;
            bb[3] += dx; bb[4] += dy; bb[5] += dz;
        } else {
            bb[0] = targetX - 0.3; bb[1] = targetY;       bb[2] = targetZ - 0.3;
            bb[3] = targetX + 0.3; bb[4] = targetY + 1.8; bb[5] = targetZ + 0.3;
        }
    }
}

// Убирает невидимый пол на Y = 0 в Level::getCubes (0x3AFA80 + 0x26F)
static bool PatchVoidFloor() {
    uint8_t* addr = reinterpret_cast<uint8_t*>(g_base + 0x3AFA80 + 0x26F);
    const uint8_t origSig[6]    = { 0x0F, 0x89, 0xC8, 0x00, 0x00, 0x00 }; // jns +0xC8
    const uint8_t patchedSig[6] = { 0xE9, 0xC9, 0x00, 0x00, 0x00, 0x90 }; // jmp +0xC9; nop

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
    std::memcpy(addr, patchedSig, sizeof(patchedSig));
    FlushInstructionCache(GetCurrentProcess(), addr, sizeof(patchedSig));
    VirtualProtect(addr, sizeof(origSig), oldProt, &oldProt);
    return true;
}

static bool PatchBytes(uintptr_t rva, const uint8_t* expected, const uint8_t* patched, size_t len) {
    uint8_t* addr = reinterpret_cast<uint8_t*>(g_base + rva);
    if (std::memcmp(addr, patched, len) == 0) {
        return true;
    }
    if (std::memcmp(addr, expected, len) != 0) {
        return false;
    }
    DWORD oldProt = 0;
    if (!VirtualProtect(addr, len, PAGE_EXECUTE_READWRITE, &oldProt)) {
        return false;
    }
    std::memcpy(addr, patched, len);
    FlushInstructionCache(GetCurrentProcess(), addr, len);
    VirtualProtect(addr, len, oldProt, &oldProt);
    return true;
}

// Убирает чёрную пустоту, плоскую границу у горизонта и затемнение тумана ниже Y = 62
static bool PatchVoidSky() {
    // 1. LevelRenderer::renderSky + 0x11F1: пропускаем верхний тёмный купол (jbe +0x47 -> jmp +0x47)
    const uint8_t sky1Orig[2]    = { 0x76, 0x47 };
    const uint8_t sky1Patched[2] = { 0xEB, 0x47 };
    bool ok1 = PatchBytes(0x00262950 + 0x11F1, sky1Orig, sky1Patched, 2);

    // 2. LevelRenderer::renderSky + 0x12EC: отключаем сам draw-вызов нижней плоскости неба (nop x5)
    const uint8_t skyDrawOrig[5]    = { 0xE8, 0x93, 0xE8, 0xD9, 0xFF };
    const uint8_t skyDrawPatched[5] = { 0x90, 0x90, 0x90, 0x90, 0x90 };
    bool ok2 = PatchBytes(0x00262950 + 0x12EC, skyDrawOrig, skyDrawPatched, 5);

    // 3. GameRenderer::setupClearColor + 0x071E: убираем затемнение тумана/фона ниже Y = 62 (jne -> nop; nop)
    const uint8_t fogOrig[2]     = { 0x75, 0x06 };
    const uint8_t fogPatched[2]  = { 0x90, 0x90 };
    bool ok3 = PatchBytes(0x00244100 + 0x071E, fogOrig, fogPatched, 2);

    return ok1 && ok2 && ok3;
}


// Перенаправляет порог урона воида в Entity::baseTick (0x3C73B0 + 0x4B8) с -64.0 на thresholdY
static bool PatchVoidDamageY(double thresholdY) {
    uint8_t* instr = reinterpret_cast<uint8_t*>(g_base + 0x3C73B0 + 0x4B8);
    // f2 0f 10 05 08 ff 3a 00  ->  movsd xmm0, [rip + 0x3AFF08] (0x777778 = -64.0)
    const uint8_t expected[8] = { 0xF2, 0x0F, 0x10, 0x05, 0x08, 0xFF, 0x3A, 0x00 };
    if (std::memcmp(instr, expected, sizeof(expected)) != 0) {
        return false;
    }

    uint8_t* dataMem = AllocNearBase(64);
    if (!dataMem) return false;
    std::memcpy(dataMem, &thresholdY, sizeof(double));

    intptr_t rel = reinterpret_cast<intptr_t>(dataMem) - static_cast<intptr_t>(reinterpret_cast<uintptr_t>(instr) + 8);
    if (rel < INT32_MIN || rel > INT32_MAX) {
        VirtualFree(dataMem, 0, MEM_RELEASE);
        return false;
    }

    DWORD oldProt = 0;
    if (!VirtualProtect(instr + 4, 4, PAGE_EXECUTE_READWRITE, &oldProt)) {
        VirtualFree(dataMem, 0, MEM_RELEASE);
        return false;
    }
    int32_t rel32 = static_cast<int32_t>(rel);
    std::memcpy(instr + 4, &rel32, 4);
    FlushInstructionCache(GetCurrentProcess(), instr, 8);
    VirtualProtect(instr + 4, 4, oldProt, &oldProt);
    return true;
}

static void __fastcall Hook_ValidatePlayerSpawnPosition(void* playerList, void* playerSharedPtr) {
    if (g_origValidateSpawnPos) {
        g_origValidateSpawnPos(playerList, playerSharedPtr);
    }
    if (!playerSharedPtr) return;
    uint8_t* player = *reinterpret_cast<uint8_t**>(playerSharedPtr);
    ForceIslandSpawnIfNeeded(player, "Spawn", true);
}

static bool PatchSpawnCall() {
    uint8_t* callSite = reinterpret_cast<uint8_t*>(g_base + RVA_PLACE_NEW_PLAYER_CALL_VAL);
    const uint8_t expected[5] = { 0xE8, 0x42, 0x1B, 0x00, 0x00 };
    if (std::memcmp(callSite, expected, sizeof(expected)) != 0) {
        return false;
    }

    g_origValidateSpawnPos = reinterpret_cast<FnValidateSpawnPos>(g_base + RVA_VALIDATE_SPAWN_POS);

    uint8_t* stub = AllocNearBase(64);
    if (!stub) return false;

    uintptr_t target = reinterpret_cast<uintptr_t>(&Hook_ValidatePlayerSpawnPosition);
    stub[0] = 0x48; stub[1] = 0xB8;
    std::memcpy(stub + 2, &target, 8);
    stub[10] = 0xFF; stub[11] = 0xE0;

    intptr_t rel = reinterpret_cast<intptr_t>(stub) - static_cast<intptr_t>(reinterpret_cast<uintptr_t>(callSite) + 5);
    if (rel < INT32_MIN || rel > INT32_MAX) {
        VirtualFree(stub, 0, MEM_RELEASE);
        return false;
    }

    DWORD oldProt = 0;
    if (!VirtualProtect(callSite, 5, PAGE_EXECUTE_READWRITE, &oldProt)) {
        VirtualFree(stub, 0, MEM_RELEASE);
        return false;
    }
    int32_t rel32 = static_cast<int32_t>(rel);
    std::memcpy(callSite + 1, &rel32, 4);
    FlushInstructionCache(GetCurrentProcess(), callSite, 5);
    VirtualProtect(callSite, 5, oldProt, &oldProt);
    return true;
}

constexpr uintptr_t RVA_RESPAWN_CALL_1       = 0x0029679F; // e8 3c 99 00 00 -> 0x2a00e0
constexpr uintptr_t RVA_RESPAWN_CALL_2       = 0x002967FD; // e8 de 98 00 00 -> 0x2a00e0
constexpr uintptr_t RVA_RESPAWN_TELEPORT_CALL = 0x002A00E0 + 0x1051; // 0x002A1131 -> 0x00292060
constexpr uintptr_t RVA_PLAYERCONN_TELEPORT  = 0x00292060;

using FnPlayerConnTeleport = void(__fastcall*)(
    void* playerConn,
    double x,
    double y,
    double z,
    float yRot,
    float xRot,
    uint64_t arg6,
    uint64_t arg7
);

static FnPlayerConnTeleport g_origRespawnTeleport = nullptr;
static thread_local int     g_respawnTargetDim    = 0;

static void __fastcall Hook_RespawnTeleport(
    void* playerConn,
    double x,
    double y,
    double z,
    float yRot,
    float xRot,
    uint64_t arg6,
    uint64_t arg7
) {
    if (g_respawnTargetDim == 0) {
        auto absd = [](double v) { return v < 0.0 ? -v : v; };
        bool belowIsland = (y < 60.0);
        bool nearCenterOffSpot = (absd(x - 2.5) <= 20.0 && absd(z - 2.5) <= 20.0) &&
                                 (absd(x - 2.5) > 0.8 || absd(z - 2.5) > 0.8);
        if (belowIsland || nearCenterOffSpot) {
            char buf[192];
            snprintf(buf, sizeof(buf),
                     "[SkyblockBridge] Respawn teleport fix: (%.2f, %.2f, %.2f) -> (2.50, 65.00, 2.50)",
                     x, y, z);
            WriteLog(buf);
            x = 2.5;
            y = 65.0;
            z = 2.5;
        }
    }
    g_origRespawnTeleport(playerConn, x, y, z, yRot, xRot, arg6, arg7);
}

static bool PatchCallSite(uintptr_t callRva, const uint8_t expected[5], uint8_t* stub) {
    uint8_t* callSite = reinterpret_cast<uint8_t*>(g_base + callRva);
    if (std::memcmp(callSite, expected, 5) != 0) {
        return false;
    }

    intptr_t rel = reinterpret_cast<intptr_t>(stub) -
                   static_cast<intptr_t>(reinterpret_cast<uintptr_t>(callSite) + 5);
    if (rel < INT32_MIN || rel > INT32_MAX) {
        return false;
    }

    DWORD oldProt = 0;
    if (!VirtualProtect(callSite, 5, PAGE_EXECUTE_READWRITE, &oldProt)) {
        return false;
    }
    int32_t rel32 = static_cast<int32_t>(rel);
    std::memcpy(callSite + 1, &rel32, 4);
    FlushInstructionCache(GetCurrentProcess(), callSite, 5);
    VirtualProtect(callSite, 5, oldProt, &oldProt);
    return true;
}

static void* __fastcall Hook_PlayerListRespawn(
    void* playerList,
    void* retOut,
    void* playerSharedPtr,
    int targetDim,
    uint8_t keepAllData
) {
    int prevDim = g_respawnTargetDim;
    g_respawnTargetDim = targetDim;
    void* ret = g_origRespawn(playerList, retOut, playerSharedPtr, targetDim, keepAllData);
    g_respawnTargetDim = prevDim;

    if (ret) {
        uint8_t* player = *reinterpret_cast<uint8_t**>(ret);
        ForceIslandSpawnIfNeeded(player, "Respawn", targetDim == 0);
    }
    return ret;
}

static bool PatchRespawn() {
    g_origRespawn         = reinterpret_cast<FnPlayerListRespawn>(g_base + RVA_PLAYERLIST_RESPAWN);
    g_origRespawnTeleport = reinterpret_cast<FnPlayerConnTeleport>(g_base + RVA_PLAYERCONN_TELEPORT);

    uint8_t* stubMem = AllocNearBase(64);
    if (!stubMem) return false;

    // stubMem[0..11] -> Hook_PlayerListRespawn
    uintptr_t respawnHook = reinterpret_cast<uintptr_t>(&Hook_PlayerListRespawn);
    stubMem[0] = 0x48; stubMem[1] = 0xB8;
    std::memcpy(stubMem + 2, &respawnHook, 8);
    stubMem[10] = 0xFF; stubMem[11] = 0xE0;

    // stubMem[16..27] -> Hook_RespawnTeleport
    uintptr_t tpHook = reinterpret_cast<uintptr_t>(&Hook_RespawnTeleport);
    stubMem[16] = 0x48; stubMem[17] = 0xB8;
    std::memcpy(stubMem + 18, &tpHook, 8);
    stubMem[26] = 0xFF; stubMem[27] = 0xE0;

    const uint8_t exp1[5]  = { 0xE8, 0x3C, 0x99, 0x00, 0x00 };
    const uint8_t exp2[5]  = { 0xE8, 0xDE, 0x98, 0x00, 0x00 };
    const uint8_t expTp[5] = { 0xE8, 0x2A, 0x0F, 0xFF, 0xFF }; // call 0x00292060

    bool ok1  = PatchCallSite(RVA_RESPAWN_CALL_1, exp1, stubMem);
    bool ok2  = PatchCallSite(RVA_RESPAWN_CALL_2, exp2, stubMem);
    bool okTp = PatchCallSite(RVA_RESPAWN_TELEPORT_CALL, expTp, stubMem + 16);

    char logBuf[128];
    snprintf(logBuf, sizeof(logBuf),
             "[SkyblockBridge] RespawnCall1=%d RespawnCall2=%d RespawnTp=%d",
             ok1, ok2, okTp);
    WriteLog(logBuf);

    return (ok1 || ok2) && okTp;
}


