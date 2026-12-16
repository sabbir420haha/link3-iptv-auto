#!/usr/bin/env python3
# Audio-language audit is rerun with PyAV <19 for compatible faster-whisper decoding (2026-12-02 retry).
"""Read-only, runner-only checks of newly discovered public IPTV candidates.
Never changes channels.json, playlist.m3u or pinned user-confirmed streams.
A network-accessible HLS fragment does not establish stream identity,
audio language, broadcast rights, or Link3 IPTV Pro playback.
"""
import concurrent.futures
import datetime
import os
import tempfile
import json
import re
import subprocess
import urllib.parse
import socket
from pathlib import Path
from update import fetch_hls_bytes, allowed, direct_media_ok, request_headers

import update as update_module

# Match the ordinary player headers explicitly published by the source M3U files.
# This affects only the read-only probe; no token or DRM handling is added.
_original_request_headers = update_module.request_headers
def _candidate_request_headers(uri, cap):
    headers = _original_request_headers(uri, cap)
    host = (urllib.parse.urlsplit(uri).hostname or "").lower()
    if host == "4ce5e2d62ee2c10e43c709f9b87c44d5.streamhost.cc":
        headers["User-Agent"] = "stream"
    if host == "116.90.120.149":
        headers["User-Agent"] = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/147.0.0.0 Safari/537.36"
    if host == "ranapkz.site":
        # The user-confirmed main Disney pin is served only with this UA.
        headers["User-Agent"] = "RANAPK"
    if host == "ranapk.online":
        # Public OPPLEX source M3U explicitly requires the RANAPK UA.
        headers["User-Agent"] = "RANAPK"
    if host == "port.denver1769.fun":
        # Public OPPLEX source M3U explicitly requires this player UA.
        headers["User-Agent"] = "Denver1769"
    if host == "cdn.pishow.tv" or host in {"cdn-2.pishow.tv", "cdn-4.pishow.tv"}:
        # Exact ordinary Android UA published beside the Disney HD M3U entry.
        headers["User-Agent"] = "Dalvik/2.1.0 (Linux; U; Android 10; SM-G975F Build/QP1A.190711.020)"
    if host == "homair-tv-production.up.railway.app":
        path = urllib.parse.urlsplit(uri).path
        headers["Referer"] = "https://www.yupptv.com/livetv" if path.endswith("/SONIC.m3u8") else "https://www.yupptv.com/"
    return headers
update_module.request_headers = _candidate_request_headers
request_headers = _candidate_request_headers

OUT = Path(__file__).with_name("three_missing_probe.json")
CANDIDATES = [
    # 2026-12-16: newly surfaced independent public Jio catalogue endpoints.
    # The source M3U explicitly labels Disney Channel HD (not Disney Junior),
    # Sonic Hindi (Jio 815, Hindi), and Sonic Bangla (Jio 1345, Bengali).
    # Read-only runner audit only; Disney must prove >=720p + Hindi; Sonic feeds
    # must yield matching media/audio. No Link3 playback or rights inference.
    {"channel":"Disney HD Hindi","url":"http://iptvcasomsapi.jprdigital.in/x-media/C0451/master.m3u8",
     "evidence":"Public GitHub gist ibrahimpasha/india_all.m3u labels exact endpoint Disney Channel HD; distinct from Disney Junior; India identity, Hindi audio and >=720p must be independently verified",
     "expected_audio":"hi","min_height":720},
    {"channel":"Sonic Hindi","url":"https://sports247.eu.org/api/app/live.php?id=815&e=.m3u8",
     "evidence":"Public GitHub Jio playlist bipuldey19/jio.m3u labels Jio ID 815 Sonic Hindi and tvg-language Hindi; runner must verify usable media and actual Hindi audio",
     "expected_audio":"hi"},
    {"channel":"Sonic Bangla","url":"https://sports247.eu.org/api/app/live.php?id=1345&e=.m3u8",
     "evidence":"Public GitHub Jio playlist Saniavijay/ec5ada120e37deaa85fefda040b4ab46 labels Jio ID 1345 Sonic Bangla and tvg-language Bengali; runner must verify usable media and Bengali audio",
     "expected_audio":"bn"},

    # 2026-12-14 fresh public India M3U lead; read-only audit only.
    {"channel":"Sonic Hindi","url":"http://103.72.101.252:8080/live/815.m3u8",
     "evidence":"Freshly indexed public India playlist ttmttm/iptv_2026/streams/in.m3u labels channel 815 as Sonic (576p); JioTV channel ID 815 is independently listed as Sonic Hindi; exact Hindi audio and media still require checks",
     "expected_audio":"hi"},

    # 2026-12-13 fresh public-list leads; runner audit only.
    {"channel":"Sonic Hindi","url":"https://jio.instream.ml/jio.php?c=sonic_Hindi&q=600&e=.m3u8",
     "evidence":"Public GitHub playlist bhatiavinod88/jio-tv-and-sony-tv labels this exact Jio channel key Sonic Hindi; HLS, spoken Hindi and media still require runner checks",
     "expected_audio":"hi"},
    {"channel":"Sonic Bangla","url":"http://live.balajibroadband.com:3500/live/1345.m3u8",
     "evidence":"Public GitHub IPTV Classic gist labels Balaji Broadband channel 1345 Sonic Bangla; separate ISP-hosted endpoint, Bengali audio and usable segments require checks",
     "expected_audio":"bn"},
    # 2026-12-12 fresh public catalogue lead; Disney Channel India (not Junior).
    # Require decoded video >=720p and Hindi audio before any consideration.
    {"channel":"Disney HD Hindi","url":"http://116.90.120.149:8000/play/a124/index.m3u8",
     "evidence":"91 Live overseas kids catalogue, refreshed 2026-11-17, lists exact endpoint as Disney Channel India; resolution, Hindi audio and stream identity still unverified",
     "expected_audio":"hi","min_height":720},

    # Fresh public playlist discoveries from 2026-12-09; audit-only.
    # JEO public M3U explicitly labels the Jio 815 feed Sonic Hindi.
    {"channel":"Sonic Hindi","url":"http://hardcore-keldysh.64-227-150-121.plesk.page:80/getm3u8/815/master.m3u8",
     "evidence":"2026-12-09 public GitHub playlist hmripon66/JEO-IPTV-Playlist-By-Techedubyte explicitly labels Jio ID 815 Sonic Hindi; public VPS host, identity/audio/segments to verify",
     "expected_audio":"hi"},
    # Public IPTV Telegram listing explicitly identifies this as Nickelodeon Sonic Hindi.
    {"channel":"Sonic Hindi","url":"http://144.217.70.181:9587/hin2/SONIC/tracks-v1a1/mono.m3u8",
     "evidence":"2026-12-09 public channel listing labels Nickelodeon Sonic Hindi; independent identity and Hindi audio still required",
     "expected_audio":"hi"},
    # Public GitHub M3U identifies Digijadoo's Sonic channel as Nick Sonic Bangla.
    {"channel":"Sonic Bangla","url":"https://edge01.iptv.digijadoo.net/live/sonic/chunks.m3u8",
     "evidence":"2026-12-09 public GitHub playlist omi17/Test labels this endpoint Nick Sonic Bangla; public CDN, Bengali audio and media require checks",
     "expected_audio":"bn"},
    # Removed: public iptv-org catalogs identify pishow channel 1243 as Chithiram (576p), not Disney Channel.
    # 2026-12-06 fresh public Jio proxy mirror candidate; read-only audit only.
    # Separate worker hostname from the previously failed direct JioCinema URL.
    {"channel":"Sonic Hindi","url":"https://jiotv.nayeemparvez.workers.dev/bpk-tv/Sonic_Nickelodeon_voot_MOB/Fallback/index.m3u8",
     "evidence":"2026-12-06 GitHub public IPTV listings map Sonic Nickelodeon to Jio stream family; this worker proxy is a distinct host from previously failed direct JioCinema endpoint; verify identity and Hindi audio",
     "expected_audio":"hi"},
    # 2026-12-05: fresh non-BDIX public GitHub playlist discovery.
    # SnehJio public kids M3U explicitly maps Jio IDs 815/1345 to Sonic Hindi/Bangla.
    # Read-only probe only; no credentials, token refresh, DRM or geo bypass.
    {"channel":"Sonic Hindi","url":"https://snehapi.in1.bitmana.io/jioapi/snehjioxx.php?c=sonic_Hindi&q=800&e=junk.m3u8","evidence":"2026-12-05 github.com/arshdeep1112/Indian-IPTV channels/iptv_kids.m3u8 explicitly labels Sonic Hindi, Jio ID 815; audio and media must be independently checked","expected_audio":"hi"},
    {"channel":"Sonic Bangla","url":"https://snehapi.in1.bitmana.io/jioapi/snehjioxx.php?c=Sonic_Bangla&q=800&e=junk.m3u8","evidence":"2026-12-05 github.com/arshdeep1112/Indian-IPTV channels/iptv_kids.m3u8 explicitly labels Sonic Bangla, Jio ID 1345; Bengali audio and media must be independently checked","expected_audio":"bn"},
    # 2026-11-03: independent public GitHub listings, non-BDIX-oriented HTTPS
    # candidates. Do NOT publish without actual media and channel/audio proof.
    {"channel":"Sonic Hindi","url":"https://madplay.live/hls/jiotv/stream.php?id=815&e=.m3u8",
     "evidence":"github.com/Mrlivetv/Fredlix playlist.html explicitly labels Sonic Hindi Jio 815; unverified media and audio",
     "expected_audio":"hi"},
    {"channel":"Sonic Bangla","url":"https://tootvnet.xyz/Jio/stream.m3u8?id=1345&e=.m3u8",
     "evidence":"github.com/Mrlivetv/DD_PORTAL BD_Playlist_by_@Fredflix1.m3u labels Sonic Bangla Jio 1345; unverified media and audio",
     "expected_audio":"bn"},
    {"channel":"Sonic Bangla","url":"https://playyonogames.in/live.php?id=1345&extension=.m3u8",
     "evidence":"github.com/Shaharum1010/Cartoon-channel- Shaharum labels Sonic Bangla 1345; source mentions referer; unauthenticated HLS probe only",
     "expected_audio":"bn"},
    # 2026-11-02 additional public-list discoveries. AUDIT ONLY: these are NOT verified streams.
    # No publishing from labels alone; require readable HLS media, independent channel/audio evidence,
    # and Disney >=720p. Reject a URL that redirects to a login page, DRM, or unrelated channel.
    {"channel":"Sonic Hindi","url":"https://public.kliv.fun/Mac21o/play.php?id=11667",
     "evidence":"github.com/fakeall12398-sketch/JIO_TV kids.m3u explicitly labels 11667 SONIC HINDI; access/identity/audio unknown",
     "expected_audio":"hi"},
    {"channel":"Sonic Bangla","url":"https://ccntv.anytv.live/nick/index.m3u8",
     "evidence":"github.com/sajubd/IPtv m3u labels URL Nick Sonic Bangla, but path says nick; high wrong-channel risk; audit only",
     "expected_audio":"bn"},
    {"channel":"Disney HD Hindi","url":"https://public.kliv.fun/Mac21o/play.php?id=11639",
     "evidence":"github.com/fakeall12398-sketch/JIO_TV kids.m3u labels DISNEY CHANNEL INDIA, separately from Disney Junior; HD/Hindi unverified",
     "expected_audio":"hi","min_height":720},
    # 2026-11-02 public JioTV channel-815 Sonic Hindi listing, non-BDIX host; runner audit only.
    {"channel":"Sonic Hindi","url":"https://jioapi.sports247.eu.org/api/app/live.php?id=815&e=.m3u8","evidence":"2026-11-02 github.com/SArun61/IPTV Jio.m3u explicitly labels channel 815 Sonic Hindi; independent identity and Hindi audio not established","expected_audio":"hi"},
    # 2026-11-02 independently published Sonic Bangla candidate; AUDIT ONLY, never auto-publish.
    {"channel":"Sonic Bangla","url":"https://its-nayeemparvez.xyz/thunder-streamz/playlist.m3u8?id=47ef0cc5248f51856","evidence":"2026-11-02 github.com/tvbd/m3uplayer m3u/subirmaxpro.m3u labels this secondary Sonic link after Sonic_Bangla_MOB; confirm identity and Bengali audio before any publication","expected_audio":"bn"},
    # 2026-11-01 newly found, publicly labeled candidates. AUDIT ONLY, never main playlist without identity, language and media proof.
    {"channel":"Disney HD Hindi","url":"https://vt-ip.vodep39240327.workers.dev/2546.m3u8","evidence":"2026-11-01 github.com/eishakilei-bd08/eitv dormns20.m3u labels Disney HD Tata Play 4; verify India identity, Hindi audio, >=720p HLS and segment","expected_audio":"hi","min_height":720},
    {"channel":"Disney HD Hindi","url":"https://ranapkx.site/FLEX/play.php?id=246763","evidence":"2026-11-01 github.com/eishakilei-bd08/eitv dormns20.m3u labels Disney HD Tata Play 5; verify real HLS and >=720p, no substitute","expected_audio":"hi","min_height":720},
    {"channel":"Disney HD Hindi","url":"https://yowaimo.in/SF-SS/19741.m3u8","evidence":"2026-11-01 github.com/eishakilei-bd08/eitv dormns20.m3u labels Disney HD Tata Play 6; audio/identity/HD unverified","expected_audio":"hi","min_height":720},
    {"channel":"Sonic Hindi","url":"http://103.180.212.191:3500/live/815.m3u8","evidence":"2026-11-01 github.com/eishakilei-bd08/eitv dormns20.m3u labels Sonic Jio ID 815; check global reachability, HLS segment, spoken Hindi; likely ISP-only","expected_audio":"hi"},
    {"channel":"Sonic Bangla","url":"http://103.139.171.5:5001/live.php?c=Sonic_Bangla&q=800&e=junk.m3u8","evidence":"2026-11-01 github.com/hmamun16/hmamun16 Bappi 2 explicitly Sonic Bangla; inspect segment and Bengali audio; possible ISP-only","expected_audio":"bn"},
    {"channel":"Sonic Bangla","url":"http://103.159.180.34:5001/live/1345.m3u8","evidence":"2026-11-01 github.com/maybetv/jojo Clarity.m3u lists Sonic Bangla Jio 1345; likely ISP-only, no publication unless independent segment/audio checks","expected_audio":"bn"},
    # 2026-11-01 newly discovered exact Sonic Hindi Jio ID 815, from nepalicana/iptv Jio FHD.m3u8; audit only.
    {"channel":"Sonic Hindi","url":"https://snehjiotv.in1.bitmana.io/snehjioox.php?c=sonic_Hindi&q=1200&e=junk.m3u8","evidence":"github.com/nepalicana/iptv Jio FHD.m3u8 labels Sonic Hindi (Jio 815); requires real HLS media and Hindi audio evidence; not user-verified","expected_audio":"hi"},
    # 2026-10-31 newly located GitHub-labeled Disney Channel INDIA; no HD/Hindi proof.
    {"channel":"Disney HD Hindi","url":"http://45.249.187.238:8081/hls/live0.m3u8","evidence":"github.com/GraphicMiles/chan-watchparty server-lib/iptv.js labels Disney Channel india; require >=720p manifest, Hindi audio and identity; audit only","expected_audio":"hi","min_height":720},
    # 2026-10-31 new independent GitHub-discovered alternatives, runner audit only; never auto-publish.
    {"channel":"Sonic Hindi","url":"https://mhdtvstream.com/live.php?id=815&e=.m3u8","evidence":"github.com/sohelkhan812421/boss SOHELKHANIPTV2025.m3u; explicitly Sonic Hindi Jio ID 815, source-specified Referer/User-Agent; no login bypass","expected_audio":"hi"},
    {"channel":"Sonic Bangla","url":"https://mhdtvstream.com/live.php?id=1345&e=.m3u8","evidence":"github.com/MohammadKobirShah/KobirIPTV KobirIPTV.m3u; Sonic Bangla ID 1345, Bengali tvg-language and source-specified Referer/User-Agent","expected_audio":"bn"},
    {"channel":"Sonic Hindi","url":"https://live.drmlive-02.workers.dev/jc/815.m3u8","evidence":"github.com/sreshtantbohidar/WATCH-LIVE-TV channels_1.m3u; public alternate for Nickelodeon Sonic; Hindi language not independently established","expected_audio":"hi"},
    {"channel":"Sonic Hindi","url":"https://drmlive.in/voot/web/815.m3u8","evidence":"github.com/sreshtantbohidar/WATCH-LIVE-TV channels_1.m3u; source labels Nickelodeon Sonic; media/audio verification pending","expected_audio":"hi"},
    {"channel":"Sonic Hindi","url":"https://jio.drmlive.net/jio/bpk-tv/sonic_Hindi_MOB/Fallback/index.m3u8","evidence":"github.com/sreshtantbohidar/WATCH-LIVE-TV channels_1.m3u; explicit sonic_Hindi Jio feed; geo/DRM and audio not confirmed","expected_audio":"hi"},
    {"channel":"Sonic Hindi","url":"https://colorsscreen.com/stream.php?id=815&e=.m3u8","evidence":"github.com/BahyOsama/marioo dd.m3u; explicitly Sonic Hindi; public alternate path, referrer may be required","expected_audio":"hi"},
    # 2026-10-31 independent public GitHub sources; runner audit only, no publication.
    {"channel":"Sonic Bangla","url":"http://103.204.43.87:8080/live/1/1/274.m3u8","evidence":"github.com/tasinislam17/test FiFa 2026 WC IPTV Channels.m3u8; exact Sonic Bangla label, network may be BDIX-only","expected_audio":"bn"},
    {"channel":"Sonic Bangla","url":"https://jio.drmlive.au/jio/bpk-tv/Sonic_Bangla_MOB/Fallback/index.m3u8","evidence":"github.com/tvbd/json tv/tv.json; Sonic Bangla ID 1345, Bengali language label; public endpoint may require access","expected_audio":"bn"},
    {"channel":"Disney HD Hindi","url":"https://prox.assadikb.workers.dev/watch/1373JP","evidence":"github.com/AssadikBitul/playlist alltvx.m3u labels Disney Channel (not Junior); HD and Hindi unconfirmed","expected_audio":"hi","min_height":720},
    {"channel":"Sonic Hindi","url":"https://madanitv.assadikb.workers.dev/live.php?id=815&e=.m3u8","evidence":"github.com/sm-monirulislam/SM-IPTV iptv_bd.m3u labels Sonic Hindi ID 815","expected_audio":"hi"},
    {"channel":"Sonic Bangla","url":"https://madanitv.assadikb.workers.dev/live.php?id=1345&e=.m3u8","evidence":"github.com/sm-monirulislam/SM-IPTV iptv_bd.m3u labels Sonic Bangla ID 1345","expected_audio":"bn"},
    # 2026-10-30 newly discovered independent public playlist endpoints; audit-only, NOT viewer-tested.
    {"channel":"Sonic Hindi","url":"https://servertvhub.site/jio/app/ts_live_815.m3u8","evidence":"github.com/fakeall12398-sketch/JIO_TV jiotv_red.m3u; explicit Sonic Hindi, Jio 815, Hindi label (unverified audio)","expected_audio":"hi"},
    {"channel":"Sonic Bangla","url":"https://servertvhub.site/jio/app/ts_live_1345.m3u8","evidence":"github.com/fakeall12398-sketch/JIO_TV jiotv_red.m3u; explicit Sonic Bangla, Jio 1345, Bengali label (unverified audio)","expected_audio":"bn"},
    {"channel":"Disney HD Hindi","url":"http://185.233.166.116/OPPLEX/play.php?id=167551&format=.m3u8","evidence":"github.com/moajzim47/moajzimofficials PHONE_VERSION_MoAj_STREAMZ_PLAY_m3u; explicitly Disney HD with public User-Agent RANAPK; identity/audio/HD unverified","expected_audio":"hi","min_height":720},
    {"channel":"Disney HD Hindi","url":"https://fifabangladesh.site/TG@RANAPKX73/OPPLEX9/play.php?id=167551","evidence":"github.com/rbhanwala/tv tv.html; Disney Channel India (not Junior), public User-Agent RANAPK; 720p and Hindi not verified","expected_audio":"hi","min_height":720},
    # User reported all earlier TEST entries do not play on Link3; never publish candidates on runner results alone.
    # 2026-10-30 newly sourced public links. Audit only: never publish without valid media, correct identity/audio, Disney >=720p, and non-BDIX evidence.
    {"channel":"Sonic Bangla","url":"https://jioplaylistdown.yecic62314.workers.dev/live.m3u8?id=1345","evidence":"gist.github.com/bdrajgaming654-byte/ea6e9c0920c99ecaf2fe454336462d6a (LAWRENCE-BD.m3u, published Aug 2026); explicitly Sonic Bangla, independent identity/audio still required","expected_audio":"bn"},
    {"channel":"Sonic Bangla","url":"https://edge01.iptv.digijadoo.net/live/sonic/chunks.m3u8","evidence":"gist.github.com/abidr/b1f537c511d1f1df965d7f3ff0f2ec36, labeled Nick Sonic Bangla; CDN host, check geo/ISP and audio independently","expected_audio":"bn"},
    {"channel":"Sonic Hindi","url":"https://filoox.vercel.app/live/34011.m3u8","evidence":"github.com/johirxofficial/johirxofficial.github.io live/otv_bd_may.m3u, labels NICK SONIC but language not confirmed","expected_audio":"hi"},
    {"channel":"Disney HD Hindi","url":"https://filoox.vercel.app/live/167551.m3u8","evidence":"github.com/johirxofficial/johirxofficial.github.io live/otv_bd_may.m3u, Disney HD ID 167551; Hindi audio and 720p not verified","expected_audio":"hi","min_height":720},
    {"channel":"Disney HD Hindi","url":"https://fifabd.xyz/OPLLX/play.m3u8?id=167551","evidence":"github.com/tvbd/m3uplayer m3u/sultan.m3u, labeled Disney HD; separate endpoint from previous KID/OPLLX tests; audio/resolution unverified","expected_audio":"hi","min_height":720},
    {"channel":"Sonic Hindi","url":"http://103.167.255.18:8085/play/a0nf/index.m3u8","evidence":"github.com/deep2772/Hindi_Punjabi-iptv-playlist Hindi_Punjabi_Merged.m3u, labeled Sonic 576p; language/region unverified","expected_audio":"hi"},
    # 2026-10-30 independent GitHub source-backed candidates; read-only HLS/audio probes.
    {"channel":"Sonic Hindi","url":"https://s2.itcnbd.live/sonic/index.m3u8","evidence":"github.com/Your-Tribal-Chief/LiveTV src/data/channels.ts; SONIC, Hindi vs Bengali identity unknown","expected_audio":"hi"},
    {"channel":"Sonic Hindi","url":"http://103.185.24.134:3001/SONIC/index.m3u8","evidence":"github.com/iptv-org/iptv streams/in.m3u; India Sonic SD 576p, spoken Hindi unconfirmed","expected_audio":"hi"},
    {"channel":"Sonic Hindi","url":"http://103.151.60.162:2122/play/a02v/index.m3u8?hls","evidence":"github.com/iptv-org/iptv streams/in.m3u; India Sonic SD 576p, spoken Hindi unconfirmed","expected_audio":"hi"},
    {"channel":"Sonic Hindi","url":"https://prod-ent-live-gm.jiocinema.com/bpk-tv/Sonic_Nickelodeon_voot_MOB/Fallback/Sonic_Nickelodeon_voot_MOB-audio_98835_hin=98800-video=765200.m3u8","evidence":"github.com/Hasibfy37/Iptv Final.m3u; Sonic Nickelodeon Hindi-specific HLS rendition; may be DRM or geo-restricted","expected_audio":"hi"},
    {"channel":"Disney HD Hindi","url":"http://port.denver1769.in/dd.php?tv=634","evidence":"github.com/riyazkhan111/mhgfvcdfx.github.io tp.html; labeled Disney HD Tata Play, not proven Hindi/720p","expected_audio":"hi","min_height":720},
    # 2026-10-29 source-backed new endpoints; read-only HLS + ffprobe audit.
    {"channel":"Disney HD Hindi","url":"https://sonamul3535.vercel.app/Disney.m3u8",
     "evidence":"github.com/arafat-anowar/iptv ip.m3u8 labels Disney HD (not Junior); India/Hindi and >=720p not established",
     "expected_audio":"hi","min_height":720},
    {"channel":"Sonic Hindi","url":"https://techiesneh.in1.bitmana.io/snehapi/jioapi/snehjioxx.php?c=sonic_Hindi&q=800&e=junk.m3u8",
     "evidence":"github.com/TheSamimMandal/SamimWorld SamimJio.m3u labels Sonic Hindi; playback and spoken audio unverified",
     "expected_audio":"hi"},
    # Newly sourced 2026-10-29. Probe only; never publish without media, identity and audio proof.
    {"channel":"Sonic Hindi","url":"https://live.dinesh29.com.np/stream/jiotv/sonichindi/master.m3u8","evidence":"github.com/CricZone/BDStreamHub index.html explicitly labels Sonic Hindi; distinct /jiotv/ relay from prior /jiotvplus/ test; viewer unverified","expected_audio":"hi"},
    {"channel":"Sonic Hindi","url":"https://prod-ent-live-gm.jiocinema.com/bpk-tv/JC_SonicNick/JCHLS/index.m3u8","evidence":"github.com/Mrdk475/mrdknew mrdk.m3u explicitly labels Sonic Hindi; different JioCinema live endpoint from previously failed /Fallback/ URL; audio unverified","expected_audio":"hi"},
    {"channel":"Sonic Bangla","url":"http://203.18.159.115/SONIC/index.m3u8","evidence":"github.com/TheShadhin/ShadhinTV tv.m3u explicitly labels Sonic Bangla; IP not within known BDIX-only range but network suitability unverified","expected_audio":"bn"},
    {"channel":"Sonic Bangla","url":"http://89.187.189.98/SONIC/index.m3u8","evidence":"github.com/TheShadhin/ShadhinTV tv.m3u lists as alternate Sonic Bangla feed; non-BDIX suitability and audio unverified","expected_audio":"bn"},
    {"channel":"Sonic Hindi","url":"https://redmi.allinonereborn.xyz/jiotv-ww/app/live.php?id=815&e=.m3u8",
     "evidence":"github.com/MuzammilShah51214/Live-Tv-786 IndianTV-Live.html; Sonic Hindi explicitly Jio channel 815; fresh 2026-10-29 audit only",
     "expected_audio":"hi"},
    {"channel":"Sonic Bangla","url":"http://103.165.93.31:8095/sonic/index.m3u8",
     "evidence":"github.com/badalbd53/Rocket-OTV badal.m3u lists Sonic; Bangla not established, Bangladesh IP may be BDIX; audit only",
     "expected_audio":"bn"},
    # 2026-10-28 fresh independent GitHub Voot feed: source explicitly labels Sonic Nickelodeon;
    # Hindi audio requires separate verification, and upstream may be geo/DRM restricted.
    {"channel":"Sonic Hindi","url":"https://prod-sports-hin-fa.jiocinema.com/bpk-tv/Sonic_Nickelodeon_voot_MOB/Fallback/index.m3u8",
     "evidence":"github.com/himuhimel251/HimelOp-Premium-Playlist Voot.m3u8; labeled Sonic Nickelodeon, Hindi not independently confirmed",
     "expected_audio":"hi"},
    # 2026-10-28: source-backed HLS candidates on the same publicly listed
    # ITCN service as a runner-reachable Disney HD feed; not yet viewer-tested.
    {"channel":"Disney HD Hindi","url":"https://s1.itcnbd.live/Disney-D/index.m3u8",
     "evidence":"github.com/eishakilei-bd08/eitv dormns20.m3u labels Disney HD (Tata Play); 2026-10-28 status.json runner audit saw 720p + media segment; Hindi audio and exact Disney identity unconfirmed",
     "expected_audio":"hi","min_height":720},
    {"channel":"Sonic Hindi","url":"https://s2.itcnbd.live/server-3/stream/cGxheWVyLnBocD9zdHJlYW09NDU.m3u8",
     "evidence":"github.com/ShahirTech/Shahir-TV-Playlist ITCN_Fresh_Ultimate.m3u labels SONIC; Hindi vs Bengali not established; audit only",
     "expected_audio":"hi"},
    # 2026-10-28: independent status.json audit previously found a real media fragment
    # at this candidate; check audio metadata/identity separately before any release.
    {"channel":"Sonic Bangla","url":"https://iptvcable.netlify.app/Altogether-007/Cartoon/SONIC.m3u8",
     "evidence":"sabbir420haha/link3-iptv-auto status.json candidate audit 2026-10-28: HLS manifest and media segment reachable from GitHub runner; source title Sonic but Bengali audio/identity unverified",
     "expected_audio":"bn"},
    # 2026-10-28: additional source-backed, non-BDIX-oriented candidates.
    # Public playlist labels alone do not verify channel identity, audio or Link3 playback.
    {"channel":"Sonic Hindi","url":"http://144.217.70.181:9587/hin2/SONIC/tracks-v1a1/mono.m3u8",
     "evidence":"github.com/yash-vardhan-github/public-file-host tv.m3u and public IPTV source index; Sonic Hindi label, Canada-hosted endpoint; independent audio not verified",
     "expected_audio":"hi"},
    {"channel":"Sonic Hindi","url":"http://103.229.254.25:7001/play/a0dl/index.m3u8",
     "evidence":"github.com/ttmttm/iptv_2026 streams/in.m3u (iptv-org mirror), Sonic (576p); Hindi language not independently confirmed",
     "expected_audio":"hi"},
    {"channel":"Sonic Bangla","url":"https://playyonogames.in/live.php?id=1345&format=.m3u8",
     "evidence":"github.com/Rapu1/0 0 playlist, explicitly Sonic Bangla Jio ID 1345 with Indian-hosted URL; format= variant not yet audited; no auth bypass",
     "expected_audio":"bn"},
    # 2026-10-27 23:39 Bangladesh time: new source-backed audit-only candidates; no viewer claims.
    {"channel":"Sonic Hindi","url":"https://hey-lookme.shop/live.php?id=815","evidence":"github.com/sm-monirulislam/SM-IPTV jio_tv.m3u, channel 815 explicitly Sonic Hindi; playlist lists HTTP referrer; no authentication bypass","expected_audio":"hi"},
    {"channel":"Sonic Bangla","url":"https://hey-lookme.shop/live.php?id=1345","evidence":"github.com/sm-monirulislam/SM-IPTV jio_tv.m3u, channel 1345 explicitly Sonic Bangla; playlist lists HTTP referrer; no authentication bypass","expected_audio":"bn"},
    {"channel":"Sonic Hindi","url":"https://mini.allinonereborn.fun/jiotv-www/app/ts_live_815.m3u8","evidence":"github.com/eishakilei-bd08/eitv f.m3u, labeled Sonic Hindi, Jio 815","expected_audio":"hi"},
    {"channel":"Sonic Bangla","url":"https://mini.allinonereborn.fun/jiotv-www/app/ts_live_1345.m3u8","evidence":"github.com/eishakilei-bd08/eitv f.m3u, labeled Sonic Bangla, Jio 1345","expected_audio":"bn"},
    {"channel":"Sonic Bangla","url":"http://live.balajibroadband.com:3500/live/1345.m3u8","evidence":"github.com/sm-monirulislam/SM-IPTV Combined_Live_TV.m3u, 2026-10-27 explicitly Sonic Bangla, India-hosted ISP; non-BDIX not proven","expected_audio":"bn"},
    {"channel":"Sonic Hindi","url":"https://ninjatv.host/star/ninjatv.m3u8?id=207.ts","evidence":"github.com/tvbd/m3uplayer m3u/splaylist.m3u, labeled IN: sonic_Hindi; identity unconfirmed","expected_audio":"hi"},
    {"channel":"Disney HD Hindi","url":"http://119.156.26.155:8000/play/a05u/index.m3u8","evidence":"github.com/tvbd/m3uplayer m3u/splaylist.m3u, labeled Disney Channel HD; Indian identity/Hindi/720p unconfirmed","expected_audio":"hi","min_height":720},
    {"channel":"Disney HD Hindi","url":"http://on.deflix.xyz:8880/live/hasan19/hasan1519/3360.m3u8","evidence":"github.com/tvbd/m3uplayer m3u/splaylist.m3u, labeled Disney India; Hindi and 720p unconfirmed","expected_audio":"hi","min_height":720},
    # 2026-10-27 fresh public GitHub candidate references. Audit-only; never promote without identity/audio checks.
    {"channel":"Sonic Hindi","url":"https://jiotv.hadinetbd.tech/jio/v1/Sonic_Hindi/Sonic_Hindi/Sonic_Hindi.m3u8",
     "evidence":"github.com/jongg57ed/jongg57 ip27october, 2026-10-27 Sonic Hindi ID 815", "expected_audio":"hi"},
    {"channel":"Sonic Hindi","url":"https://sonamul3535.vercel.app/Sonic-Hindi.m3u8",
     "evidence":"github.com/arafat-anowar/iptv ip.m3u8, specifically Sonic Hindi", "expected_audio":"hi"},
    {"channel":"Sonic Bangla","url":"https://cdn.nayeemparvez.workers.dev/bpk-tv/Sonic_Bangla_MOB/Fallback/index.m3u8",
     "evidence":"github.com/freedish2024/personal-project.sr Sun.m3u, labeled Nick Bangla despite Sonic_Bangla path; identity conflicting, probe only", "expected_audio":"bn"},
    {"channel":"Sonic Bangla","url":"https://techiesneh.in1.bitmana.io/snehapi/jioapi/snehjioxx.php?c=Sonic_Bangla&q=800&e=junk.m3u8",
     "evidence":"github.com/TheSamimMandal/SamimWorld SamimJio.m3u, Sonic Bangla channel label", "expected_audio":"bn"},
    # 2026-10-27 source-backed new public-list entries; independent probe ONLY.
    # Never promote these without HLS segment + channel identity + audio evidence.
    {"channel":"Disney HD Hindi","url":"http://103.153.39.34:8000/play/a04o/index.m3u8",
     "evidence":"github.com/Sonuiptvnew/Sonuiptvnew Sonuiptvfree; labeled Disney (India identity, Hindi and HD still unconfirmed)",
     "expected_audio":"hi","min_height":720},
    {"channel":"Sonic Hindi","url":"http://103.153.39.34:8000/play/a04p/index.m3u8",
     "evidence":"github.com/riyad456/supernetIPTV live; labeled Sonic (2), language unconfirmed",
     "expected_audio":"hi"},
    {"channel":"Sonic Hindi","url":"https://allinonereborn.com/tatatv.php?id=11667",
     "evidence":"github.com/Bhavesh0a/Index Index6; explicitly SONIC HINDI",
     "expected_audio":"hi"},
    {"channel":"Sonic Hindi","url":"http://mohitweb.zapto.org:7878/live/high/815.m3u8",
     "evidence":"github.com/Bhavesh0a/Index Index6; Jio ID 815 explicitly Sonic Hindi",
     "expected_audio":"hi"},
    {"channel":"Sonic Hindi","url":"http://jo123.biz/jweb/m3u8.php?c=sonic_Hindi&q=1200&e=.m3u8",
     "evidence":"github.com/mahmud31132/bdix-tv mahmud.m3u; explicitly Sonic Hindi; host public reachability unknown",
     "expected_audio":"hi"},
    {"channel":"Sonic Hindi","url":"http://pkr.cinepex.tv:8278/sonichindikdin/playlist.m3u8",
     "evidence":"github.com/TamannaJain2710/iptv Customised_iptv.m3u; Sonic Hindi label",
     "expected_audio":"hi"},
    {"channel":"Sonic Bangla","url":"http://jo123.biz/jweb/m3u8.php?c=Sonic_Bangla&q=400&e=.m3u8",
     "evidence":"github.com/mahmud31132/bdix-tv Expire.m3u; explicitly Sonic Bangla; host public reachability unknown",
     "expected_audio":"bn"},
    # 2026-10-26 newly sourced from public GitHub M3U labels; probe-only.
    # These hosts are not assumed non-BDIX or authorized, and channel identity,
    # audio language and HD must all be independently confirmed before use.
    {"channel":"Disney HD Hindi","url":"https://allinonereborn.tech/doordarshan.m3u8?id=634",
     "evidence":"github.com/Junan02/bdiptvtest all unfiltered.m3u; explicitly DISNEY HINDI HD, identity/720p unconfirmed",
     "expected_audio":"hi","min_height":720},
    {"channel":"Sonic Hindi","url":"https://admin.himel-op.top/Join-Telegram-@HimelOP_Official/tiptop-op.m3u8?id=1134",
     "evidence":"github.com/StarFlixofficial/Personal-File Himel op 2; explicitly Sonic Hindi",
     "expected_audio":"hi"},
    {"channel":"Sonic Bangla","url":"https://fifabangladesh.live/@RANAPKX73/stream.m3u8?id=1345&e=.m3u8",
     "evidence":"github.com/joyesh24/ip.m3u ip.m3u; explicitly Sonic Bangla ID 1345",
     "expected_audio":"bn"},
    # 2026-10-25 fresh public source-backed, read-only HLS/audio probes.
    {"channel":"Disney HD Hindi","url":"https://fifabd.xyz/KIDxRANAPK/play.m3u8?id=167551","evidence":"github.com/BahyOsama/marioo dd.m3u; Disney India 167551 source, not verified Hindi/HD","expected_audio":"hi","min_height":720},
    {"channel":"Disney HD Hindi","url":"https://fifabd.xyz/KID/play.m3u8?id=167551","evidence":"github.com/Mpdishtv/MPDISHTV README.md; Disney Hindi 167551, HD unverified","expected_audio":"hi","min_height":720},
    {"channel":"Sonic Hindi","url":"https://serverbackupchannel.xyz/jiotvchannel/autoq.php?c=sonic_Hindi&e=.m3u8","evidence":"github.com/GhostHostBD/tvlink JIO serverbackupchannel; explicitly Sonic Hindi","expected_audio":"hi"},
    {"channel":"Sonic Hindi","url":"https://mini1.allinonereborn.xyz/jiotv-ww192/app/ts_live_815.m3u8","evidence":"github.com/sohelkhan812421/boss SOHELKHAN2025IPTV.m3u; explicitly Sonic Hindi ID 815","expected_audio":"hi"},
    {"channel":"Sonic Bangla","url":"https://serverbackupchannel.xyz/jiotvchannel/autoq.php?c=Sonic_Bangla&e=.m3u8","evidence":"github.com/GhostHostBD/tvlink JIO serverbackupchannel; explicitly Sonic Bangla","expected_audio":"bn"},
    {"channel":"Disney HD Hindi","url":"http://zeestb1.online/dhoom.php?id=11385","evidence":"github.com/swapnilpachare2/tv dhoom.m3u; labeled IN: DISNEY CHANNEL HINDI HD, unverified","expected_audio":"hi","min_height":720},
    {"channel":"Disney HD Hindi","url":"https://sambhavilove1769.000webhostapp.com/Denver/Dhoom.php?id=11385","evidence":"github.com/infinitytechcmp/msx tataplay.m3u; labeled IN: DISNEY CHANNEL HINDI HD, unverified","expected_audio":"hi","min_height":720},
    {"channel":"Sonic Hindi","url":"https://madplay.live/jiotv/app/live/815/null/index.m3u8","evidence":"github.com/hasanmamunctg/hasanmamunctg manik; Jio ID 815 explicitly Sonic Hindi","expected_audio":"hi"},
    {"channel":"Sonic Hindi","url":"https://madplay.live/player/jiotv.php?id=sonic_Hindi_MOB/Fallback/index.m3u8","evidence":"github.com/tvs6/livetv; explicitly Sonic Hindi channel ID","expected_audio":"hi"},
    {"channel":"Sonic Bangla","url":"https://serverbackupchannel.xyz/jiotvchannel/app/live/1345/Sonic_Bangla/index.m3u8",
     "evidence":"Public M3U exposes a JioTV channel-ID 1345 relay; probe separately and do not assume it is usable.",
     "expected_audio":"bn",
     "identity_sources":[
       "github.com/Hasibfy37/Iptv/Final.m3u: exact URL path and channel label Sonic Bangla",
       "github.com/channeliptv0/IPTV/Master/jiotvplus.m3u.m3u8: JioTV Sonic Bangla channel ID and official logo"
     ]},
    {"channel":"Sonic Bangla","url":"https://jiotv.nayeemparvez.workers.dev/bpk-tv/Sonic_Bangla_MOB/Fallback/index.m3u8","evidence":"github.com/freedish2024/personal-project.sr Kids; explicitly Sonic Bangla MOB","expected_audio":"bn"},
    {"channel":"Sonic Bangla","url":"http://103.135.208.14/live/ibox/bd/58.m3u8","evidence":"github.com/fahadskt/IPTV-Playlists Old/IBOX TV; explicitly Sonic Bangla; may be BDIX-only","expected_audio":"bn"},
    {"channel":"Sonic Bangla","url":"https://madplay.live/jiotv/app/live/1345/null/index.m3u8","evidence":"github.com/hasanmamunctg/hasanmamunctg manik; Jio ID 1345 explicitly Sonic Bangla","expected_audio":"bn"},
    {"channel":"Sonic Bangla","url":"https://tv.googledrivelinks.com/live.php?c=Sonic_Bangla&q=1200&e=junk.m3u8","evidence":"github.com/Nafis495/iptv WOW; Jio ID 1345 Bengali","expected_audio":"bn"},
    {
        "channel": "Disney HD Hindi",
        "url": "http://stream-7b694ce7e.nmbs.top/m3u/Kids/c86abe8bd6.m3u8",
        "evidence": "github.com/technl/Hanssettings - Disney Channel Hindi label (NOT HD evidence)",
        "expected_audio": "hi",
        "min_height": 720,
    },
    {
        "channel": "Sonic Hindi",
        "url": "http://4ce5e2d62ee2c10e43c709f9b87c44d5.streamhost.cc/m3u8/Kids/4415aa98f2f6f59.m3u8",
        "evidence": "github.com/imranemon1/emon - SONIC NICKELODEON SONIC HINDI label",
        "expected_audio": "hi",
    },
    {
        "channel": "Sonic Bangla",
        "url": "https://ott.bingebd.com/live/ngrp:ZXOrtTn-asdt-s78TYU34GTX-03as-f7as-1ffd2-t1682a-sgh32x-zp3e-dsf-3b7aa-ort_621h_sWT564hQW_AQTY1025_sonicPQRT_9653SDE_s9023FGWQ_uiou_f36erxty_fort63_DH/playlist.m3u8",
        "evidence": "github.com/skmasum98/IPTV - Sonic Bangla label",
        "expected_audio": "bn",
    },
    # 2026-10-25: Independently listed on public GitHub M3U files, all
    # read-only probes. Not user-confirmed; no changes to the main playlist.
    {"channel":"Disney HD Hindi",
     "url":"https://live.dinesh29.com.np/stream/jiotvplus/disneychannel/master.m3u8",
     "evidence":"Three independent public M3U sources map this exact JioTV+ endpoint to Disney Channel and list Disney Junior separately; verify Hindi audio and >=720p.",
     "expected_audio":"hi","min_height":720,
     "identity_sources":[
       "github.com/channeliptv0/IPTV/Master/jiotvplus.m3u.m3u8: exact Disney Channel endpoint; Disney Junior is a separate entry",
       "github.com/MohitSK/merateevee/dinesh29-assorted: exact Disney Channel endpoint; Disney Junior is a separate entry",
       "github.com/sreshtantbohidar/WATCH-LIVE-TV/channels.m3u: exact endpoint with separate Disney Channel and Disney Junior logos"
     ]},
    {"channel":"Disney HD Hindi",
     "url":"https://web.cwabdtv.eu.org/live/disnepchannel/index.m3u8",
     "evidence":"github.com/tvbd/m3uplayer tplay/main.js; Disney server alternative, identity/language/HD unconfirmed",
     "expected_audio":"hi","min_height":720},
    {"channel":"Sonic Hindi",
     "url":"https://live.dinesh29.com.np/stream/jiotvplus/sonichindi/master.m3u8",
     "evidence":"Three independent public M3U lists identify this exact JioTV+ endpoint as Sonic Hindi; retry with longer timeout.",
     "expected_audio":"hi",
     "identity_sources":[
       "github.com/channeliptv0/IPTV/Master/jiotvplus.m3u.m3u8: exact URL, Sonic Hindi id and official channel logo",
       "github.com/MohitSK/merateevee/dinesh29-assorted: exact URL, Sonic Hindi id and official channel logo",
       "github.com/hardiksaini10/rdp/nash.m3u: exact URL and Sonic Hindi channel logo"
     ]},
    {"channel":"Sonic Hindi",
     "url":"https://snehapi.in1.bitmana.io/jioapi/snehjioxx.php?c=sonic_Hindi&q=800&e=junk.m3u8",
     "evidence":"github.com/arshdeep1112/Indian-IPTV channels/iptv_kids.m3u8; Sonic Hindi Jio 815",
     "expected_audio":"hi"},
    {"channel":"Sonic Hindi",
     "url":"https://jio.drmlive.au/jio/bpk-tv/sonic_Hindi_MOB/Fallback/index.m3u8",
     "evidence":"github.com/MAUSHAMRAJ/Jiotv jio.m3u; Sonic Hindi ID 815, different endpoint from viewer pin",
     "expected_audio":"hi"},
    {"channel":"Sonic Bangla",
     "url":"https://live.dinesh29.com.np/stream/jiotvplus/sonicbangla/master.m3u8",
     "evidence":"Three independent public M3U lists identify this exact JioTV+ endpoint as Sonic Bangla; retry with longer timeout.",
     "expected_audio":"bn",
     "identity_sources":[
       "github.com/channeliptv0/IPTV/Master/jiotvplus.m3u.m3u8: exact URL, Sonic Bangla id and official channel logo",
       "github.com/MohitSK/merateevee/dinesh29-assorted: exact URL, Sonic Bangla id and official channel logo",
       "github.com/Raisanbd/moive-rplex/toffee.m3u: exact URL and Sonic Bangla channel artwork"
     ]},
    {"channel":"Sonic Bangla",
     "url":"https://snehapi.in1.bitmana.io/jioapi/snehjioxx.php?c=Sonic_Bangla&q=800&e=junk.m3u8",
     "evidence":"github.com/arshdeep1112/Indian-IPTV channels/iptv_kids.m3u8; Sonic Bangla Jio 1345",
     "expected_audio":"bn"},
    {"channel":"Sonic Bangla",
     "url":"http://198.195.239.50:8095/sonic/index.m3u8",
     "evidence":"github.com/stablesports711-hue/stable-sports-iptv STABLE-SPORTS TV.m3u; explicitly Sonic Bangla, outside BD IP; header possibly needed",
     "expected_audio":"bn"},
    # 2026-10-25: additional public-source candidates, probe-only; preserve user pins.
    {"channel":"Disney HD Hindi","url":"http://port.denver1769.in/ulpl2.php?tv=4538","evidence":"github.com/mahenkpatel/m3u mahendra.m3u; Disney Channel HD label, India/Hindi unconfirmed","expected_audio":"hi","min_height":720},
    {"channel":"Sonic Hindi","url":"https://tamilultra.tv/api/jiotv.m3u8?id=815","evidence":"github.com/khankimagi23221/okk-1 kids.m3u; Sonic Hindi ID 815, published referer","expected_audio":"hi"},
    {"channel":"Sonic Bangla","url":"https://tamilultra.tv/api/jiotv.m3u8?id=1345","evidence":"github.com/khankimagi23221/okk-1 kids.m3u; Sonic Bangla ID 1345, published referer","expected_audio":"bn"},
    {"channel":"Sonic Hindi","url":"https://tv.001133.xyz/live/815.m3u8","evidence":"github.com/mahenkpatel/m3u raigarh.m3u; Sonic Hindi ID 815","expected_audio":"hi"},
    {"channel":"Sonic Bangla","url":"https://playyonogames.in/live.php?id=1345&extension=.m3u8","evidence":"github.com/Shaharum1010/Cartoon-channel-/Shaharum; Sonic Bangla ID 1345, published referer","expected_audio":"bn"},
    # 2026-10-28 newly discovered public playlist links, independent HLS segment and audio-metadata tests only.
    {"channel":"Sonic Hindi","url":"https://keralamaxtv.com/vt/stream.m3u8?id=Sonic_Nickelodeon","evidence":"github.com/freedish2024/personal-project.sr Allinkids.Com, labeled Sonic; Hindi not independently confirmed","expected_audio":"hi"},
    {"channel":"Sonic Bangla","url":"https://mhdtv.co.in/jio/app/live/1345/Sonic_Bangla/index.m3u8","evidence":"github.com/Hasibfy37/Iptv Final.m3u, explicitly Sonic Bangla 1345","expected_audio":"bn"},

    # 2026-12-10 fresh public overseas-kids listing: Sonic India (not Disney Junior/Nick Jr.).
    # Endpoint is in a Pakistan ASN, outside Bangladesh BDIX; Hindi audio must still be verified.
    {"channel":"Sonic Hindi","url":"http://116.90.120.149:8000/play/a12e/index.m3u8",
     "evidence":"1024rd.com/iptv/overseas?cat=kids labels this exact URL Sonic India; iptvshub Sonic.in EPG lists Hindi among available audio languages; iptv-org confirms Sonic.in identity. Confirm actual Hindi track with ffprobe/speech.",
     "expected_audio":"hi",
     "identity_sources":[
       "1024rd.com/iptv/overseas?cat=kids: exact endpoint labelled Sonic India",
       "iptvshub.net/channels/stations/in/sonic: Sonic.in audio languages include Hindi",
       "github.com/iptv-org/iptv/streams/in.m3u: Sonic.in identity"
     ]},
    # 2026-12-10 fresh public GitHub playlist lead for Disney Channel India HD.
    # Hindi audio and >=720p must be independently confirmed; never substitute Disney Junior.
    {"channel":"Disney HD Hindi","url":"http://116.90.120.149:8000/play/a11r/index.m3u8",
     "evidence":"github.com/whytechofficial/FliXtended assets/live_tv/ganga.m3u labels Disney Channel India HD with DisneyChannelIndiaHD.ta@HD; Hindi audio and >=720p must be independently confirmed.",
     "expected_audio":"hi","min_height":720,
     "identity_sources":[
       "github.com/whytechofficial/FliXtended/assets/live_tv/ganga.m3u: Disney Channel India HD tvg-id",
       "github.com/Xenon-V/iptv: DisneyChannel.in@HD identity and official channel logo"
     ]},
    # 2026-12-10 new path for public JioTV+ Sonic Bangla. Earlier /jiotvplus/ route timed out.
    {"channel":"Sonic Bangla","url":"https://live.dinesh29.com.np/stream/jiotv/sonicbangla/master.m3u8",
     "evidence":"Independent public JioTV+ channel catalogues label Sonic Bangla ID 1345 with official logo; this /jiotv/ route is distinct from the /jiotvplus/ path.",
     "expected_audio":"bn",
     "identity_sources":[
       "github.com/channeliptv0/IPTV/Master/jiotvplus.m3u.m3u8: Jio Sonic Bangla ID 1345 and official logo",
       "github.com/MohitSK/merateevee/dinesh29-assorted: Sonic Bangla channel identity"
     ]},
    # 2026-12-02 run: fresh public non-BDIX-oriented endpoints plus the existing
    # user-confirmed Disney Main pin as a quality/identity baseline.
    {
        "channel": "Disney HD Hindi",
        "url": "http://ranapkz.site/TATABD/play.php?id=167551&format=.m3u8",
        "evidence": "Existing Main pin; user confirmed Link3 playback with RANAPK User-Agent. Public lists map ID 167551 to Disney Channel India (not Disney Junior); this run must still verify Hindi audio and >=720p.",
        "expected_audio": "hi",
        "min_height": 720,
        "user_verified_link3": True,
        "already_published": True,
        "identity_sources": [
            "github.com/moajzim47/moajzimofficials: Disney HD, ID 167551, RANAPK player header",
            "github.com/rbhanwala/tv: Disney Channel India (not Disney Junior), ID 167551",
        ],
    },
    {
        "channel": "Disney HD Hindi",
        "url": "http://116.90.120.149:8000/play/a11r/index.m3u8",
        "evidence": "github.com/whytechofficial/FliXtended assets/live_tv/ganga.m3u explicitly labels Disney Channel India HD; tvg-id DisneyChannelIndiaHD.ta@HD. Audio language must be checked; reject if Tamil or unknown.",
        "expected_audio": "hi",
        "min_height": 720,
        "identity_sources": [
            "github.com/whytechofficial/FliXtended: Disney Channel India HD",
            "github.com/Xenon-V/iptv: DisneyChannel.in@HD mapping and official Disney Channel HD logo",
        ],
        "source_network_note": "116.90.120.0/24 is announced by AS23750 GERRYS INFORMATION TECHNOLOGY PVT LTD, Pakistan (IPinfo); outside Bangladesh and not a BDIX prefix.",
        "network_verified_non_bdix": True,
    },
    {
        "channel": "Sonic Hindi",
        "url": "http://70.39.83.58:8278/sonichindikdin/playlist.m3u8",
        "evidence": "github.com/Sonuiptvnew/Sonuiptvnew sonuiptv-kids.m3u explicitly labels Sonic Hindi and uses the Jio Sonic Hindi logo. Host 70.39.83.0/24 is announced by AS46844 PNAP-CHG FDCS (US hosting), not a Bangladesh BDIX prefix.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/Sonuiptvnew/Sonuiptvnew: exact URL labelled Sonic Hindi with Jio Sonic Hindi logo",
            "github.com/nepalicana/iptv: Jio channel ID 815 mapped to Sonic Hindi with official Jio logo",
        ],
    },
    {
        "channel": "Sonic Hindi",
        "url": "http://103.151.60.162:2122/play/a02v/index.m3u8?hls",
        "evidence": "iptv-org/iptv streams/in.m3u lists this as Sonic (576p); a separate public Xenon-V/iptv list maps Sonic.in@SD. Hindi audio is not assumed and must be confirmed by stream metadata.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/iptv-org/iptv streams/in.m3u: Sonic (576p)",
            "github.com/Xenon-V/iptv india_us.m3u8: Sonic.in@SD and official Sonic logo",
        ],
    },
    {
        "channel": "Sonic Bangla",
        "url": "https://madplay.live/hls/jiotv/stream.php?id=1345&e=.m3u8",
        "evidence": "github.com/Mrlivetv/Fredlix playlist.html publishes the public Jio 1345 relay; independent public Jio playlists map channel ID 1345 to Sonic Bangla/Bengali. The same host's ID 815 route previously timed out, so this distinct ID/path must pass fresh checks.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/Mrlivetv/Fredlix: public Jio ID 1345 relay",
            "github.com/arshdeep1112/Indian-IPTV channels/iptv_kids.m3u8: ID 1345 Sonic Bangla, Bengali group, official Jio logo",
        ],
    },


    # 2026-12-02 fresh global Jio/Cloudflare relays and the Discovery-worker family.
    {
        "channel": "Disney HD Hindi",
        "url": "https://app-re.sm-monirul-islam-rs.workers.dev/Disny-Channel-Hindi/index.m3u8",
        "evidence": "Public directory candidate on the same global Cloudflare Worker family as the user-confirmed Discovery Bangla relay. Exact public source specifies OTT-KING TV 1.0 User-Agent; Hindi and >=720p still require verification.",
        "expected_audio": "hi",
        "min_height": 720,
        "identity_sources": [
            "github.com/moajzim47/moajzimofficials: Disney HD, Tata/Jio ID 167551",
            "github.com/rbhanwala/tv: Disney Channel India, not Disney Junior, ID 167551",
        ],
    },
    {
        "channel": "Sonic Hindi",
        "url": "https://app-re.sm-monirul-islam-rs.workers.dev/sonic-hindi/index.m3u8",
        "evidence": "Fresh route candidate on the same public Cloudflare Worker family as the user-confirmed Discovery Bangla relay; validate actual channel and Hindi audio before use.",
        "expected_audio": "hi",
        "identity_sources": [
            "tvbd/json tv/tv.json: Jio ID 815, Sonic Hindi, language Hindi, official Jio logo",
            "github.com/nepalicana/iptv Jio FHD playlist: ID 815 Sonic Hindi, official logo",
        ],
    },
    {
        "channel": "Sonic Bangla",
        "url": "https://app-re.sm-monirul-islam-rs.workers.dev/sonic-bangla/index.m3u8",
        "evidence": "Retry of the public Sonic Bangla route on the same Cloudflare Worker family as Discovery Bangla; older runner audit was unsuccessful, so this remains a fresh recheck only.",
        "expected_audio": "bn",
        "identity_sources": [
            "tvbd/json tv/tv.json: Jio ID 1345, Sonic Bangla, language Bengali, official Jio logo",
            "github.com/arshdeep1112/Indian-IPTV: ID 1345 Sonic Bangla, Bengali group, official Jio logo",
        ],
    },
    {
        "channel": "Sonic Hindi",
        "url": "https://jio.drmlive.au/jio/bpk-tv/sonic_Hindi_MOB/Fallback/index.m3u8",
        "evidence": "tvbd/json tv/tv.json publishes this exact public HLS URL for Jio channel 815, Sonic Hindi, language Hindi, official Jio logo.",
        "expected_audio": "hi",
        "identity_sources": [
            "tvbd/json tv/tv.json: ID 815 Sonic Hindi, Hindi",
            "github.com/nepalicana/iptv Jio FHD playlist: ID 815 Sonic Hindi",
        ],
    },
    {
        "channel": "Sonic Bangla",
        "url": "https://jio.drmlive.au/jio/bpk-tv/Sonic_Bangla_MOB/Fallback/index.m3u8",
        "evidence": "tvbd/json tv/tv.json publishes this exact public HLS URL for Jio channel 1345, Sonic Bangla, language Bengali, official Jio logo.",
        "expected_audio": "bn",
        "identity_sources": [
            "tvbd/json tv/tv.json: ID 1345 Sonic Bangla, Bengali",
            "github.com/arshdeep1112/Indian-IPTV: ID 1345 Sonic Bangla, Bengali group",
        ],
    },
    {
        "channel": "Sonic Bangla",
        "url": "https://cdn.nayeemparvez.workers.dev/bpk-tv/Sonic_Bangla_MOB/Fallback/index.m3u8",
        "evidence": "Fresh Cloudflare Worker HLS URL listed in freedish2024/Sun.m3u as Sonic Bangla; cross-check Jio ID 1345 and Bengali language against tvbd/json.",
        "expected_audio": "bn",
        "identity_sources": [
            "freedish2024/Sun.m3u: Sonic Bangla Jio Worker HLS URL",
            "tvbd/json tv/tv.json: ID 1345 Sonic Bangla, language Bengali",
        ],
    },
    {
        "channel": "Sonic Bangla",
        "url": "http://rcsfacility.com/jiotv/live.php?c=Sonic_Bangla&q=1200&e=junk.m3u8",
        "evidence": "Fresh public Jio relay listed in sashagor786/iptv10.m3u8 as Sonic Bangla; expected audio must be confirmed by HLS/FFprobe/Whisper.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/sashagor786/iptv10.m3u8: Sonic_Bangla Jio relay",
            "tvbd/json tv/tv.json: ID 1345 Sonic Bangla, language Bengali",
        ],
    },
    {
        "channel": "Sonic Hindi",
        "url": "https://prod-sports-north-gm.jiocinema.com/bpk-tv/Sonic_Nickelodeon_voot_MOB/Fallback/Sonic_Nickelodeon_voot_MOB-audio_98835_hin=98800-video=765200.m3u8",
        "evidence": "Fresh direct Jio rendition URL from public Hasibfy37/Iptv M3U; URL explicitly selects Hindi audio. This is a different rendition URL from the previously user-reported failing master index.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/Hasibfy37/Iptv Final.m3u: Sonic Nickelodeon direct rendition with audio_..._hin",
            "tvbd/json tv/tv.json: Jio ID 815 Sonic Hindi, language Hindi",
        ],
    },
    {
        "channel": "Sonic Hindi",
        "url": "http://prod-sports-north-gm.jiocinema.com/bpk-tv/Sonic_Nickelodeon_voot_MOB/Fallback/Sonic_Nickelodeon_voot_MOB-audio_98835_hin=98800-video=765200.m3u8",
        "evidence": "HTTP variant of the public direct Jio Hindi rendition; distinct from the failed HTTPS master URL and tested without DRM or authentication bypass.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/Hasibfy37/Iptv Final.m3u: Sonic Nickelodeon direct rendition with audio_..._hin",
            "tvbd/json tv/tv.json: Jio ID 815 Sonic Hindi, language Hindi",
        ],
    },

    {"channel":"Sonic Hindi","url":"https://jcevents.jiocinema.com/bpk-tv/JC_SonicNick/JCHLS/index.m3u8",
     "evidence":"Fresh public JioCinema catalog and M3U sources identify this exact endpoint as Sonic, Hindi; old expired cookie headers are intentionally omitted.",
     "expected_audio":"hi",
     "identity_sources":[
       "github.com/ttoor5/discoveryplus/jc.json: exact JCHLS URL, Sonic name, Hindi language and official Sonic artwork",
       "github.com/MohammadKobirShah/KobirIPTV: exact JCHLS URL, tvg-id 815, Hindi language and official Sonic artwork"
     ]},
    {"channel":"Sonic Hindi","url":"https://prod-sports-hin-fa.jiocinema.com/bpk-tv/JC_SonicNick/JCHLS/index.m3u8",
     "evidence":"Alternative JioCinema Hindi CDN hostname exposed by a public Sonic channel playlist; no cookies or DRM handling.",
     "expected_audio":"hi",
     "identity_sources":[
       "github.com/sreshtantbohidar/WATCH-LIVE-TV/channels.m3u: Jio Sonic Hindi mapping and this alternate CDN endpoint",
       "github.com/Maxmentor/JioCinema-M3U-Playlist/Jiocinema.m3u: JC_SonicNick mapped to Sonic Hindi with official artwork"
     ]},
    {"channel":"Sonic Hindi","url":"https://prod-ent-live-gm.jiocinema.com/bpk-tv/JC_SonicNick/JCHLS/JC_SonicNick-audio_98841_hin=98800-video=301200/master.m3u8",
     "evidence":"Public player page exposes the Hindi-specific JioCinema Sonic audio rendition; probe without cookies or DRM handling.",
     "expected_audio":"hi",
     "identity_sources":[
       "github.com/Samarthsattani66/Tg-teamrohitoffical4500: exact HLS variant path explicitly contains audio_..._hin",
       "github.com/Maxmentor/JioCinema-M3U-Playlist: JC_SonicNick mapped to Sonic Hindi with official artwork"
     ]},
    {"channel":"Disney HD Hindi","url":"https://allinonereborn.000webhostapp.com/Dhoom.php?id=11385",
     "evidence":"Two public Tata Play M3U lists label ID 11385 Disney Channel Hindi HD and list Disney Junior separately as ID 2096; verify real India feed, Hindi audio and >=720p.",
     "expected_audio":"hi","min_height":720,
     "identity_sources":[
       "github.com/swapnilpachare2/tv/freedishPlayer.m3u: Tata Play ID 11385 labelled Disney Channel Hindi HD",
       "github.com/infinitytechcmp/msx/m3u/tataplay.m3u: Tata Play ID 11385 labelled Disney Channel Hindi HD; Disney Junior is separate ID 2096"
     ]},

    {
        "channel": "Sonic Hindi",
        "url": "http://116.90.120.149:8000/play/a12d/index.m3u8",
        "evidence": "Fresh 91 Live overseas kids directory (updated 2026-12-08) lists this exact endpoint as Sonic India; IPTVshub Sonic.in EPG identifies Hindi as an available SD-feed audio language. Verify actual Hindi audio and Sonic identity before use.",
        "expected_audio": "hi",
        "identity_sources": [
            "1024rd.com/iptv/overseas?cat=kids: exact endpoint labelled Sonic India",
            "iptvshub.net/channels/stations/in/sonic: Sonic.in SD feed lists Hindi among its audio languages",
            "github.com/iptv-org/iptv/streams/in.m3u: Sonic.in channel identity"
        ],
        "source_network_note": "116.90.120.0/24 is announced by AS23750 GERRYS INFORMATION TECHNOLOGY PVT LTD, Pakistan (IPinfo); outside Bangladesh and not a BDIX prefix.",
        "network_verified_non_bdix": True
    },
    {"channel":"Sonic Hindi","url":"http://14.102.123.50:5001/live/815.m3u8",
     "evidence":"Public JioTV proxy endpoint. Multiple independent public M3U lists map JioTV ID 815 to Sonic Hindi/Hindi; publish only if the GitHub runner can fetch real HLS segments from the public internet.",
     "expected_audio":"hi",
     "identity_sources":[
       "github.com/BDIXIPTVHUB/BDIXIPTVHUB/jio_tv.m3u: exact URL, JioTV ID 815, Hindi language and Sonic Hindi logo",
       "github.com/Mrlivetv/Fredlix/jiotv.m3u: exact URL, JioTV ID 815, Hindi language and Sonic Hindi logo",
       "github.com/Developer-Kishor/livetv/channels.m3u: exact URL, JioTV ID 815, Hindi language and official Sonic Hindi logo",
       "github.com/ItsIsmailRobin/SkyBDIPTV/index.html: exact URL labelled Sonic Hindi"
     ],
     "source_network_note":"14.102.123.0/24 is announced by AS133594 World Phone Infrastructure Services Pvt Ltd, India; not a Bangladesh BDIX prefix.",
     "network_verified_non_bdix":True},
    {"channel":"Sonic Bangla","url":"http://14.102.123.50:5001/live/1345.m3u8",
     "evidence":"Public JioTV proxy endpoint. Multiple independent public M3U lists map JioTV ID 1345 to Sonic Bangla/Bengali; publish only if the GitHub runner can fetch real HLS segments from the public internet.",
     "expected_audio":"bn",
     "identity_sources":[
       "github.com/BDIXIPTVHUB/BDIXIPTVHUB/jio_tv.m3u: exact URL, JioTV ID 1345, Bengali language and Sonic Bangla logo",
       "github.com/Mrlivetv/Fredlix/jiotv.m3u: exact URL, JioTV ID 1345, Bengali language and Sonic Bangla logo",
       "github.com/Developer-Kishor/livetv/channels.m3u: exact URL, JioTV ID 1345, Bengali language and official Sonic Bangla logo",
       "github.com/kallu11/Indian-channel-/iptv.m3u: exact URL labelled Sonic Bangla"
     ],
     "source_network_note":"14.102.123.0/24 is announced by AS133594 World Phone Infrastructure Services Pvt Ltd, India; not a Bangladesh BDIX prefix.",
     "network_verified_non_bdix":True},

    # 2026-12-02 fresh public-list candidates; runner-only audit, never auto-publish.
    {"channel":"Disney HD Hindi","url":"https://allinonereborn.com/oplex.m3u8?id=167551","evidence":"rkbro23 kidz.m3u labels Disney HD ID 167551, separate from Disney Junior","expected_audio":"hi","min_height":720,"identity_sources":["github.com/rkbro23/rk_playlist/kidz.m3u: Disney HD ID 167551, distinct from Disney Junior","github.com/fakeall12398-sketch/JIO_TV/kids.m3u: IN Disney HD ID 167551, separate from Disney Junior","github.com/johirxofficial/johirxofficial.github.io/live/otv_bd_may.m3u: Disney HD ID 167551 with Disney Channel logo"]},
    {"channel":"Disney HD Hindi","url":"https://allinonereborn.com/oplx11.m3u8?id=167551","evidence":"Public update.py catalogue lists this alternate Tata Play ID 167551 route; audio and HD must be verified","expected_audio":"hi","min_height":720,"identity_sources":["github.com/rkbro23/rk_playlist/kidz.m3u: Disney HD ID 167551, separate from Disney Junior","github.com/fakeall12398-sketch/JIO_TV/kids.m3u: IN Disney HD ID 167551, separate from Disney Junior"]},
    {"channel":"Disney HD Hindi","url":"https://allinonereborn.com/opplex1991.m3u8?id=167551","evidence":"Public update.py catalogue lists this alternate Tata Play ID 167551 route; audio and HD must be verified","expected_audio":"hi","min_height":720,"identity_sources":["github.com/rkbro23/rk_playlist/kidz.m3u: Disney HD ID 167551, separate from Disney Junior","github.com/fakeall12398-sketch/JIO_TV/kids.m3u: IN Disney HD ID 167551, separate from Disney Junior"]},
    {"channel":"Disney HD Hindi","url":"https://www.redbooks.site/x11.php?id=167551.m3u8","evidence":"Public JIO_TV M3U labels ID 167551 as IN Disney HD, separate from Disney Junior","expected_audio":"hi","min_height":720,"identity_sources":["github.com/fakeall12398-sketch/JIO_TV/kids.m3u: exact URL labelled IN Disney HD, separate Disney Junior entry","github.com/johirxofficial/johirxofficial.github.io/live/otv_bd_may.m3u: ID 167551 labelled Disney HD with Disney Channel logo"]},
    {"channel":"Disney HD Hindi","url":"https://fifabd.xyz/OPLLX/play.m3u8?id=167551","evidence":"Public M3U from tvbd/m3uplayer labels ID 167551 Disney HD; alternate OPLLX path not previously probed","expected_audio":"hi","min_height":720,"identity_sources":["github.com/tvbd/m3uplayer/m3u/sultan.m3u: exact URL labelled Disney HD","github.com/fakeall12398-sketch/JIO_TV/kids.m3u: Disney Channel India ID 167551, separate from Disney Junior"]},
    {"channel":"Sonic Hindi","url":"http://103.168.18.83:80/zan/app/ts_live_815.m3u8","evidence":"Public JioTV M3U lists ID 815 as Sonic Hindi; globally routable Indian host","expected_audio":"hi","identity_sources":["github.com/phisher98/Utils/15APR2024.m3u: exact URL labelled Sonic Hindi, Jio ID 815","github.com/TarunG78/livetv/playlist.m3u: exact URL labelled Sonic Hindi, Jio ID 815"]},
    {"channel":"Sonic Bangla","url":"http://103.168.18.83:80/zan/app/ts_live_1345.m3u8","evidence":"Public JioTV M3U lists ID 1345 as Sonic Bangla; globally routable Indian host","expected_audio":"bn","identity_sources":["github.com/phisher98/Utils/15APR2024.m3u: exact URL labelled Sonic Bangla, Jio ID 1345","github.com/TarunG78/livetv/playlist.m3u: exact URL labelled Sonic Bangla, Jio ID 1345"]},
    {"channel":"Sonic Hindi","url":"https://mini.allinonereborn.online/jiotv-ww323/app/ts_live_815.m3u8","evidence":"Fresh alternate public JioTV proxy domain; channel 815 explicitly Sonic Hindi","expected_audio":"hi","identity_sources":["github.com/rkbro23/rk_playlist/JIOTV.m3u: exact URL and Hindi language for Sonic Hindi","github.com/sohelkhan812421/boss/SOHELKHAN2025IPTV.m3u: independent Jio ID 815 Sonic Hindi mapping"]},
    {"channel":"Sonic Bangla","url":"https://mini.allinonereborn.online/jiotv-ww323/app/ts_live_1345.m3u8","evidence":"Fresh alternate public JioTV proxy domain; channel 1345 explicitly Sonic Bangla","expected_audio":"bn","identity_sources":["github.com/rkbro23/rk_playlist/JIOTV.m3u: exact URL and Bengali language for Sonic Bangla","github.com/sohelkhan812421/boss/SOHELKHAN2025IPTV.m3u: independent Jio ID 1345 Sonic Bangla mapping"]},
    {"channel":"Sonic Bangla","url":"http://103.180.212.191:3500/live/1345.m3u8","evidence":"Public India-hosted M3U lists Sonic Bangla Jio ID 1345; new 1345 path, separate from the previously checked 815 path","expected_audio":"bn","identity_sources":["github.com/Shariar-Ahamed/online-tv-streaming-platform/other_channel_file/tv-channels-network.m3u: exact URL labelled Sonic Bangla","github.com/badalbd53/Rocket-OTV/hindi: exact URL labelled Sonic Bangla with official Jio logo"]},
    {"channel":"Sonic Bangla","url":"http://tv.bdiptv.store/live/restreax/refstream/242.m3u8","evidence":"Public M3U explicitly labels Sonic Bangla HD; runner must prove it is globally reachable beyond any local ISP","expected_audio":"bn","identity_sources":["github.com/channeliptv0/IPTV/Master/Bangla.m3u: exact URL labelled Sonic Bangla HD, official Sonic Bangla logo","github.com/sohelkhan812421/boss/SOHELKHAN2025IPTV.m3u: exact URL labelled Sonic Bangla"]},
    {"channel":"Sonic Hindi","url":"http://103.162.136.235:4500/play/a01k/index.m3u8","evidence":"Independent public M3U labels this exact stream Sonic Nickelodeon Hindi; public Pakistan-hosted IP, not BDIX","expected_audio":"hi","identity_sources":["github.com/8figalltimepro/special-train/Freecatv-56.m3u8: exact URL labelled Sonic Nickeloden Hindi","github.com/theForg8/ItsPremiumBro/Secrex.m3u: exact URL labelled Sonic in the Kids group"]},
    {"channel":"Sonic Hindi","url":"http://103.84.57.155:8000/play/a03y/index.m3u8","evidence":"Independent public lists label the exact feed Nickelodeon Sonic; spoken Hindi must be verified rather than inferred from its generic name","expected_audio":"hi","identity_sources":["github.com/softonfile/iptv/in-bd.m3u8: exact URL labelled Nickelodeon Sonic (MULTI), official Sonic logo","github.com/KMABIDHASAN63/XYZ/Website.m3u: exact URL labelled NICKELODEON SONIC"]},
    {"channel":"Sonic Bangla","url":"https://mini1.allinonereborn.xyz/jiotv-ww192/app/ts_live_1345.m3u8","evidence":"Public JioTV M3U lists ID 1345 as Sonic Bangla; alternate Jio proxy route not previously probed","expected_audio":"bn","identity_sources":["github.com/sohelkhan812421/boss/SOHELKHAN2025IPTV.m3u: exact URL labelled Sonic Bangla ID 1345","github.com/rkbro23/rk_playlist/JIOTV.m3u: independent Sonic Bangla ID 1345 and Bengali language mapping"]},

    # 2026-12-02 fresh public non-BDIX source discoveries; audit only.
    # Disney feeds must prove India/Disney Channel identity, Hindi speech and >=720p;
    # a separate Disney Junior URL in the same source is explicitly not accepted.
    {"channel":"Disney HD Hindi","url":"https://feed.play.mv/live/10005200/QjZ4g9TmAa/master.m3u8",
     "evidence":"Public M3U sources: tipslab/indian-bangla-iptv premium-fhd.m3u explicitly says Disney Channel (Hindi); imranemon1/emon Iptv.m3u and Robertlittle2469 Kids Playlist independently label Disney Channel Hindi. Hindi, India identity and >=720p still require media verification.",
     "expected_audio":"hi","min_height":720,
     "identity_sources":[
       "github.com/tipslab/indian-bangla-iptv/premium-fhd.m3u: exact feed explicitly labelled Disney Channel (Hindi)",
       "github.com/imranemon1/emon/Iptv.m3u: exact feed labelled Disney Channel-Hindi 3, separate from Disney Junior",
       "github.com/Robertlittle2469/porn/Kids Playlist/kids.m3u: exact feed labelled Disney Channel Hindi; Disney Junior separately listed"
     ]},
    {"channel":"Disney HD Hindi","url":"https://cloud.plus-dns.com/live/88752.m3u8",
     "evidence":"Two public M3U sources label this exact feed Disney Channel and list Disney Junior separately at 88753. Require Hindi speech, actual India-feed identity and >=720p before publication.",
     "expected_audio":"hi","min_height":720,
     "identity_sources":[
       "github.com/tahsin-i-naim/iptv/Channel-List-One.m3u: exact feed labelled DISNEY CHANNEL, distinct from NICKELODEON and NICK JR",
       "github.com/sohelkhan812421/boss/SOHELKHANIPTV2025.m3u: exact feed labelled Disney Channel; Disney Junior separately listed at 88753"
     ]},
    {"channel":"Disney HD Hindi","url":"https://disneyhindi-lh.akamaihd.net/i/disneyhindi_1@174991/master.m3u8",
     "evidence":"Public Hindi IPTV validator M3U explicitly labels this Akamai hostname Disney Channel Hindi [IN] [International Hindi]; verify current HLS, speech and >=720p.",
     "expected_audio":"hi","min_height":720,
     "identity_sources":[
       "github.com/Abhiboss07/HindiIPTVValidator/ENHANCED_HINDI_GUIDE.md: exact Akamai URL labelled Disney Channel Hindi, country IN"
     ]},
    # Jio CDN publishes a channel-specific Hindi audio rendition; do not use a
    # generic Sonic master if this explicit rendition is reachable.
    {"channel":"Sonic Hindi","url":"https://prod-ent-live-gm.jiocinema.com/bpk-tv/Sonic_Nickelodeon_voot_MOB/Fallback/Sonic_Nickelodeon_voot_MOB-audio_98835_hin=98800-video=765200.m3u8",
     "evidence":"github.com/Hasibfy37/Iptv/Final.m3u publishes this exact Sonic Jio Hindi rendition; ak-office-pvt/aklive-v3 Voot master independently lists the Sonic Hindi audio rendition. Require live media, decoded audio and spoken Hindi.",
     "expected_audio":"hi",
     "identity_sources":[
       "github.com/Hasibfy37/Iptv/Final.m3u: exact URL follows the Sonic channel label and names the Hindi audio rendition",
       "github.com/ak-office-pvt/aklive-v3/master/m3u8/Voot/Sonic_Nickelodeon.m3u8: independent Sonic master lists Hindi audio rendition with resolution variants"
     ]},
    {"channel":"Sonic Hindi","url":"https://prod-sports-north-gm.jiocinema.com/bpk-tv/Sonic_Nickelodeon_voot_MOB/Fallback/Sonic_Nickelodeon_voot_MOB-audio_98835_hin=98800-video=765200.m3u8",
     "evidence":"Independent public Jio Voot master lists this exact Hindi audio rendition for Sonic Nickelodeon; test direct rendition rather than the previously failing generic master.",
     "expected_audio":"hi",
     "identity_sources":[
       "github.com/ak-office-pvt/aklive-v3/master/m3u8/Voot/Sonic_Nickelodeon.m3u8: exact Sonic Hindi rendition and variant metadata",
       "github.com/Hasibfy37/Iptv/Final.m3u: Sonic Jio feed with Hindi audio track mapping"
     ]},
    # Public sources label this endpoint SONIC; spoken Bengali must be detected
    # before it can be accepted as the requested Sonic Bangla channel.
    {"channel":"Sonic Bangla","url":"http://14.102.123.50:9080/play/a05z",
     "evidence":"Independent public M3U lists from Ferdos-Live-Tv, Mrlivetv and Mostak label this exact endpoint SONIC with the Sonic logo. It is not assumed to be Bangla; Bengali speech must be verified.",
     "expected_audio":"bn",
     "identity_sources":[
       "github.com/Ferdos-Live-Tv/VIP/dd.m3u: exact endpoint labelled SONIC with official Sonic logo",
       "github.com/Mrlivetv/BD_Playlist_by_-Fredflix1.m3u/index.m3u: exact endpoint labelled SONIC with Sonic logo",
       "github.com/Mostak840590/BD_Playlist_400-_Channels/index.m3u: independent exact endpoint labelled SONIC"
     ]},

    # 2026-12-02 additional public HLS endpoints found in independent M3U files.
    {"channel":"Sonic Hindi","url":"http://4ce5e2d62ee2c10e43c709f9b87c44d5.streamhost.cc/m3u8/Kids/4415aa98f2f6f59.m3u8",
     "evidence":"Two public M3U sources explicitly label this exact URL SONIC NICKELODEON SONIC HINDI; the source M3U declares User-Agent=stream. Verify HLS media and spoken Hindi.",
     "expected_audio":"hi",
     "identity_sources":[
       "github.com/junaid33/dark/india.m3u: exact URL labelled SONIC NICKELODEON SONIC HINDI",
       "github.com/imranemon1/emon/Playlist-Kids.m3u8: exact URL labelled SONIC NICKELODEON SONIC HINDI"
     ]},
    {"channel":"Disney HD Hindi","url":"http://103.131.212.138:8000/play/a03u/index.m3u8",
     "evidence":"One public PasteCode M3U labels this endpoint Disney Channel HD. Test only as a lead; require independent India/Disney identity evidence, Hindi audio and >=720p before publication.",
     "expected_audio":"hi","min_height":720,
     "identity_sources":[
       "pastecode.io public IPTV M3U (2022): exact endpoint labelled Disney Channel HD"
     ]},

    # 2026-12-02 new public non-BDIX source leads with independent channel labels.
    {"channel":"Disney HD Hindi","url":"http://116.90.120.149:8000/play/a11r/index.m3u8",
     "evidence":"Two independent public M3U lists identify this exact feed as Disney Channel India HD (1080p); verify actual Hindi speech and decoded >=720p video before publication.",
     "expected_audio":"hi","min_height":720,
     "identity_sources":[
       "github.com/Teekpoqid/iptv/iptvorg-hindi.m3u: exact URL labelled Disney Channel (India) HD (1080p), separate from Disney Junior",
       "github.com/whytechofficial/FliXtended/assets/live_tv/ganga.m3u: exact URL labelled Disney Channel India HD"
     ]},
    {"channel":"Sonic Hindi","url":"http://103.140.254.2:3500/live/815.m3u8",
     "evidence":"Public HLS list labels channel ID 815 SONIC; independent JioTV channel map identifies ID 815 as Sonic Hindi with Hindi language and official logo. Verify actual spoken Hindi.",
     "expected_audio":"hi",
     "identity_sources":[
       "github.com/KaneenApp/NeuroSources/playlist/b1otto-Kids.m3u: exact endpoint /live/815.m3u8 labelled SONIC in Hindi kids group",
       "github.com/SArun61/IPTV/Jio.m3u: Jio channel ID 815 explicitly Sonic Hindi, tvg-language Hindi"
     ]},
    {"channel":"Sonic Bangla","url":"http://103.140.254.2:3500/live/1345.m3u8",
     "evidence":"Public Notes.io M3U labels exact endpoint Sonic Bangla, ID 1345, Bengali language and official Jio logo; independent JioTV list maps ID 1345 to Sonic Bangla. Verify actual Bengali speech.",
     "expected_audio":"bn",
     "identity_sources":[
       "notes.io/euScX: exact endpoint /live/1345.m3u8 labelled Sonic Bangla, tvg-language Bengali",
       "github.com/SArun61/IPTV/Jio.m3u: Jio channel ID 1345 explicitly Sonic Bangla, tvg-language Bengali"
     ]},
    {"channel":"Sonic Bangla","url":"https://jioapi.sports247.eu.org/api/app/live.php?id=1345&e=.m3u8",
     "evidence":"Two public Jio M3U sources label this exact API URL Sonic Bangla, ID 1345, Bengali language and official Jio logo.",
     "expected_audio":"bn",
     "identity_sources":[
       "github.com/SArun61/IPTV/Jio.m3u: exact API URL labelled Sonic Bangla, Bengali",
       "github.com/Jazzdar1/darfree.tv/Jio.m3u: exact API URL labelled Sonic Bangla, Bengali"
     ]},
    {"channel":"Sonic Bangla","url":"https://sports247.eu.org/api/app/live.php?id=1345&e=.m3u8",
     "evidence":"Two public Jio M3U/Gist sources label this exact API URL Sonic Bangla, ID 1345, Bengali language and official Jio logo.",
     "expected_audio":"bn",
     "identity_sources":[
       "gist.github.com/Saniavijay/ec5ada120e37deaa85fefda040b4ab46: exact API URL labelled Sonic Bangla, ID 1345, Bengali",
       "gist.github.com/bipuldey19/583ab22d8fc340e1e9e1ca8cf11659e9: exact API URL labelled Sonic Bangla, ID 1345, Bengali"
     ]},

    # 2026-12-02 fresh public direct-HLS sources (not the old proxy wrappers).
    # All labels remain leads only; media, decoded audio, spoken language and
    # Disney India >=720p are checked below before any publication.
    {
        "channel": "Disney HD Hindi",
        "url": "http://70.39.83.58:8278/disneychannelhindikdin/playlist.m3u8",
        "evidence": "Three public M3Us label this exact direct HLS URL Disney Channel Hindi; require actual Disney Channel India identity, Hindi audio and >=720p.",
        "expected_audio": "hi",
        "min_height": 720,
        "identity_sources": [
            "github.com/Sonuiptvnew/Sonuiptvnew/Sonuiptvfree: exact URL labelled Disney Channel [H] under Kids Hindi",
            "github.com/imranemon1/emon/New bdix connected.m3u: exact URL labelled Disney Channel under the Indian group",
            "github.com/riyad456/supernetIPTV/live: exact URL labelled Disney Channel-Hindi (2)"
        ]
    },
    {
        "channel": "Sonic Hindi",
        "url": "http://70.39.83.58:8278/sonichindikdin/playlist.m3u8",
        "evidence": "Multiple public M3Us label this exact direct HLS URL Sonic Hindi/Nickelodeon Sonic Hindi; spoken Hindi must still be verified.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/Sonuiptvnew/Sonuiptvnew/sonuiptv-kids.m3u: exact URL labelled Sonic Hindi, Jio ID 004 and official Sonic Hindi logo",
            "github.com/Robertlittle2469/porn/Kids Playlist/kids.m3u: exact URL labelled Sonic Hindi, Jio ID 004",
            "github.com/imranemon1/emon/Iptv.m3u: exact URL listed in the Kids section as Sonic 2"
        ]
    },
    {
        "channel": "Sonic Hindi",
        "url": "https://prod-sports-north-gm.jiocinema.com/bpk-tv/Sonic_Nickelodeon_voot_MOB/Fallback/Sonic_Nickelodeon_voot_MOB-audio_98835_hin=98800-video=1578400.m3u8",
        "evidence": "Public Jio Voot master exposes this exact 720p rendition on the explicit Hindi audio track; reject protected/DRM or geo-blocked responses.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/ak-office-pvt/aklive-v3/master/m3u8/Voot/Sonic_Nickelodeon.m3u8: exact 1280x720 Hindi audio rendition",
            "github.com/Hasibfy37/Iptv/Final.m3u: Sonic Jio channel ID 815 with Hindi audio mapping"
        ]
    },
    {
        "channel": "Sonic Hindi",
        "url": "https://prod-sports-north-gm.jiocinema.com/bpk-tv/Sonic_Nickelodeon_voot_MOB/Fallback/Sonic_Nickelodeon_voot_MOB-audio_98835_hin=98800-video=2600000.m3u8",
        "evidence": "Public Jio Voot master exposes this exact 1080p rendition on the explicit Hindi audio track; reject protected/DRM or geo-blocked responses.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/ak-office-pvt/aklive-v3/master/m3u8/Voot/Sonic_Nickelodeon.m3u8: exact 1920x1080 Hindi audio rendition",
            "github.com/Hasibfy37/Iptv/Final.m3u: Sonic Jio channel ID 815 with Hindi audio mapping"
        ]
    },
    {
        "channel": "Sonic Bangla",
        "url": "http://robi.iptv.digijadoo.net/live/sonic/chunks.m3u8",
        "evidence": "Public M3Us explicitly label this Robi/DigiJadoo direct HLS endpoint Sonic Bangla; verify real Bengali audio and live segments.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/jibon5259/Iptv/play.m3u: exact URL labelled Sonic [BANGLA]",
            "github.com/jibon5259/Iptv/ipzone.m3u: exact URL labelled JD_Sonic with official Sonic logo",
            "github.com/vraomoturi/smartiptv-playlist/New Playlists/09-09-2020 AMARNETTV LIVE IPTV.m3u: exact URL labelled Sonic [BANGLA]"
        ]
    },
    {
        "channel": "Sonic Bangla",
        "url": "http://robi.iptv.digijadoo.net:443/live/sonic/chunks.m3u8",
        "evidence": "Public M3U lists this exact port-443 endpoint under Sonic Bangla; probe separately from the default-port URL.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/fahadskt/IPTV-Playlists/Old/Abdalla: exact URL labelled Sonic Bangla",
            "github.com/jibon5259/Iptv/play.m3u: same Robi Sonic [BANGLA] service on default port"
        ]
    },
    {
        "channel": "Sonic Bangla",
        "url": "https://stream.amrbd.com/Sonic/tracks-v1a1/mono.m3u8",
        "evidence": "A public M3U lists this direct HLS backup immediately after its Sonic Bangla entry; exploratory only until a second independent exact-URL identity source is found.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/fahadskt/IPTV-Playlists/Old/Abdalla: direct Sonic Bangla backup HLS URL"
        ]
    },

    # 2026-12-02 fresh public M3U discoveries; no BDIX IP endpoints or old failed URLs.
    {
        "channel": "Disney HD Hindi",
        "url": "http://stream-7b694ce7e.nmbs.top/m3u/Kids/c86abe8bd6.m3u8",
        "evidence": "Two independent public playlists label this exact direct HLS URL Disney Channel Hindi; India identity, Hindi audio and >=720p remain mandatory.",
        "expected_audio": "hi",
        "min_height": 720,
        "identity_sources": [
            "github.com/technl/Hanssettings/e2_hanssettings_19e_23e/userbouquet.stream_jeugd.tv: exact URL labelled Disney Channel Hindi",
            "github.com/lolz1990/my/kids.m3u: exact URL labelled Disney Hindi",
            "github.com/Abhiboss07/HindiIPTVValidator/ENHANCED_HINDI_GUIDE.md: Disney Channel Hindi, country IN",
            "iptv-org channel metadata for DisneyChannel.in: India channel identity and supported Hindi language"
        ]
    },
    {
        "channel": "Sonic Hindi",
        "url": "https://hiskidxd.com/T5/JIOTV/app/live.php?id=815&e=.m3u8",
        "evidence": "Fresh public Jio M3U maps ID 815 to Sonic Hindi with official Jio logo; require decoded Hindi audio and usable HLS segments.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/GhostHostBD/tvlink/Jio TV hiskidxd: exact URL labelled Sonic Hindi with official Jio Sonic Hindi logo",
            "github.com/SArun61/IPTV/Jio.m3u: Jio channel ID 815 maps to Sonic Hindi/Hindi",
            "iptv-org channel metadata for Sonic.in: India channel and Hindi language"
        ]
    },
    {
        "channel": "Sonic Bangla",
        "url": "https://hiskidxd.com/T5/JIOTV/app/live.php?id=1345&e=.m3u8",
        "evidence": "Fresh public Jio M3U maps ID 1345 to Sonic Bangla with official Jio logo; require decoded Bengali audio and usable HLS segments.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/GhostHostBD/tvlink/Jio TV hiskidxd: exact URL labelled Sonic Bangla with official Jio Sonic Bangla logo",
            "github.com/Maxmentor/Max-LiveTv-Web/master-playlist.m3u: Jio ID 1345 maps to Sonic Bangla, Bengali",
            "github.com/Bhavesh0a/index2/Index2.html: Jio ID 1345 maps to Sonic Bangla, Bengali"
        ]
    },
    {
        "channel": "Sonic Hindi",
        "url": "https://fifabangladesh2-xyz-ekkj.spidy.online/VHOD/NEW/go.php?id=Sonic_Nickelodeon_voot_MOB",
        "evidence": "Fresh public M3U labels this public endpoint Sonic Hindi; endpoint must return readable HLS and actual Hindi audio before it can qualify.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/Shaharum1010/Cartoon-channel-/Shaharum: exact endpoint labelled Sonic Hindi",
            "github.com/GhostHostBD/tvlink/Jio TV hiskidxd: Jio ID 815 maps to Sonic Hindi",
            "github.com/ak-office-pvt/aklive-v3/master/m3u8/Voot/Sonic_Nickelodeon.m3u8: explicit Hindi audio track for Sonic Nickelodeon"
        ]
    },


    # 2026-12-02 fresh non-BDIX-oriented public Jio/Tata relays.
    # Read-only probes only: require live media bytes, two independent identity sources,
    # actual Hindi/Bengali audio, and Disney >=720p before any playlist publication.
    {
        "channel": "Sonic Hindi",
        "url": "https://jio.jiotv.link/api/app/live.php?id=815&e=.m3u8",
        "evidence": "Fresh public Jio M3U maps this endpoint to Sonic Hindi, Jio ID 815, Hindi audio and official logo.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/AlahiMajnurOsama/Tv/JioTv.m3u: exact URL, ID 815, Sonic Hindi, tvg-language Hindi",
            "github.com/swapnilpachare2/tv/jiotv.m3u: independent ID 815 mapping to Sonic Hindi, Hindi"
        ]
    },
    {
        "channel": "Sonic Bangla",
        "url": "https://jio.jiotv.link/api/app/live.php?id=1345&e=.m3u8",
        "evidence": "Fresh public Jio M3U maps this endpoint to Sonic Bangla, Jio ID 1345, Bengali audio and official logo.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/AlahiMajnurOsama/Tv/JioTv.m3u: exact URL, ID 1345, Sonic Bangla, tvg-language Bengali",
            "github.com/swapnilpachare2/tv/jiotv.m3u: independent ID 1345 mapping to Sonic Bangla, Bengali"
        ]
    },
    {
        "channel": "Sonic Hindi",
        "url": "https://qrpay.fun/TS-JioTV-main/app/live.php?id=815&e=.m3u8",
        "evidence": "Fresh public JioTV M3U explicitly labels this endpoint Sonic Hindi with Hindi language.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/swapnilpachare2/tv/jiotv.m3u: exact URL, ID 815, Sonic Hindi, Hindi",
            "github.com/AlahiMajnurOsama/Tv/JioTv.m3u: independent ID 815 mapping to Sonic Hindi, Hindi"
        ]
    },
    {
        "channel": "Sonic Bangla",
        "url": "https://qrpay.fun/TS-JioTV-main/app/live.php?id=1345&e=.m3u8",
        "evidence": "Fresh public JioTV M3U explicitly labels this endpoint Sonic Bangla with Bengali language.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/swapnilpachare2/tv/jiotv.m3u: exact URL, ID 1345, Sonic Bangla, Bengali",
            "github.com/AlahiMajnurOsama/Tv/JioTv.m3u: independent ID 1345 mapping to Sonic Bangla, Bengali"
        ]
    },
    {
        "channel": "Sonic Hindi",
        "url": "http://techmaxlive.ml/live.php?c=sonic_Hindi&q=1200&e=junk.m3u8",
        "evidence": "Public M3U explicitly labels this as Sonic Hindi; test only as a fresh public HLS candidate.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/rudrow/iptv/shima: exact endpoint labelled Sonic Hindi",
            "github.com/AlahiMajnurOsama/Tv/JioTv.m3u: Jio ID 815 maps to Sonic Hindi with Hindi language and official logo"
        ]
    },
    {
        "channel": "Sonic Bangla",
        "url": "https://snehjiotv.in1.bitmana.io/snehjioox.php?c=Sonic_Bangla&q=1200&e=junk.m3u8",
        "evidence": "Public Jio FHD M3U explicitly labels this endpoint Sonic Bangla, ID 1345, with the official Sonic Bangla logo.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/nepalicana/iptv/Jio FHD.m3u8: exact endpoint, ID 1345, Sonic Bangla and official logo",
            "github.com/AlahiMajnurOsama/Tv/JioTv.m3u: independent ID 1345 mapping to Sonic Bangla, Bengali"
        ]
    },
    {
        "channel": "Sonic Bangla",
        "url": "https://4v9v.short.gy/sonban.m3u8",
        "evidence": "Public M3U labels this short HLS endpoint SONIC BANGLA; redirect and actual feed identity must be verified.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/rudrow/iptv/shima: exact endpoint labelled SONIC.BANGLA LTWS",
            "github.com/AlahiMajnurOsama/Tv/JioTv.m3u: Jio ID 1345 maps to Sonic Bangla with Bengali language and official logo"
        ]
    },
    {
        "channel": "Sonic Hindi",
        "url": "https://condo-located-vitamins-please.trycloudflare.com/app/live.php?id=815&e=.m3u8",
        "evidence": "Public Jio M3U explicitly labels this Cloudflare endpoint Sonic Hindi, ID 815, Hindi language.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/Azeemkureshi/My-Playlist/My.Playlist.m3u8: exact endpoint, ID 815, Sonic Hindi, tvg-language Hindi",
            "github.com/AlahiMajnurOsama/Tv/JioTv.m3u: independent ID 815 mapping to Sonic Hindi, Hindi"
        ]
    },
    {
        "channel": "Sonic Bangla",
        "url": "https://condo-located-vitamins-please.trycloudflare.com/app/live.php?id=1345&e=.m3u8",
        "evidence": "Public Jio M3U explicitly labels this Cloudflare endpoint Sonic Bangla, ID 1345, Bengali language.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/Azeemkureshi/My-Playlist/My.Playlist.m3u8: exact endpoint, ID 1345, Sonic Bangla, tvg-language Bengali",
            "github.com/AlahiMajnurOsama/Tv/JioTv.m3u: independent ID 1345 mapping to Sonic Bangla, Bengali"
        ]
    },
    {
        "channel": "Disney HD Hindi",
        "url": "http://jasss.whf.bz/SAINI/play.m3u8?id=11639",
        "evidence": "Fresh public M3U labels this Tata relay DISNEY CHANNEL INDIA; HD and Hindi audio remain unverified.",
        "expected_audio": "hi",
        "min_height": 720,
        "identity_sources": [
            "github.com/Arsks12/stalker/mixed.m3u: exact endpoint labelled DISNEY CHANNEL INDIA; Disney Junior is a separate ID",
            "github.com/Little-Singham/G/M3U8: independent Tata channel ID 11639 mapped to DISNEY CHANNEL INDIA"
        ]
    },
    {
        "channel": "Sonic Hindi",
        "url": "http://jasss.whf.bz/SAINI/play.m3u8?id=11667",
        "evidence": "Fresh public M3U explicitly labels this Tata relay SONIC HINDI.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/Arsks12/stalker/mixed.m3u: exact endpoint labelled SONIC HINDI",
            "github.com/Little-Singham/G/M3U8: independent Tata channel ID 11667 mapped to SONIC"
        ]
    },
    {
        "channel": "Disney HD Hindi",
        "url": "https://mini.allinonereborn.site/tatatv/tatatvnew.php?id=11639",
        "evidence": "Fresh public M3U labels this Tata relay DISNEY CHANNEL INDIA; no assumption of HD or Hindi audio.",
        "expected_audio": "hi",
        "min_height": 720,
        "identity_sources": [
            "github.com/Little-Singham/G/M3U8: exact endpoint, ID 11639, DISNEY CHANNEL INDIA",
            "github.com/Arsks12/stalker/mixed.m3u: independent ID 11639 labelled DISNEY CHANNEL INDIA; Disney Junior is separate"
        ]
    },
    {
        "channel": "Sonic Hindi",
        "url": "https://mini.allinonereborn.site/tatatv/tatatvnew.php?id=11667",
        "evidence": "Fresh public M3U labels this Tata relay SONIC; Hindi audio must be proven by stream metadata or speech.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/Little-Singham/G/M3U8: exact endpoint, ID 11667, SONIC",
            "github.com/Arsks12/stalker/mixed.m3u: independent ID 11667 labelled SONIC HINDI"
        ]
    },


    # 2026-12-02 additional India-HD Disney candidates from independent public M3U mirrors.
    # Disney Junior and Disney International HD have separate IDs; require the exact DisneyChannel.in@HD
    # feed, >=720p decoded video and Hindi audio before considering any publication.
    {
        "channel": "Disney HD Hindi",
        "url": "http://66.102.126.10:8000/play/a013/index.m3u8",
        "evidence": "Multiple public M3Us label this exact endpoint Disney Channel (India) HD 1080p; Hindi audio still must be proven.",
        "expected_audio": "hi",
        "min_height": 720,
        "identity_sources": [
            "github.com/Raul824/music_m3u/in-iptv-playlist.m3u8: exact URL, DisneyChannel.in@HD, Disney Channel (India) HD 1080p",
            "github.com/omkaarsavant/iptv/iptv.m3u: independent exact URL and DisneyChannel.in@HD 1080p",
            "github.com/MehmanDadashov/aura-iptv/playlists/kids.m3u: exact URL, Disney Channel India HD 1080p, separate Disney Junior"
        ]
    },
    {
        "channel": "Disney HD Hindi",
        "url": "http://66.102.120.18:8000/play/a013/index.m3u8",
        "evidence": "Independent public M3Us label this endpoint Disney Channel India HD 1080p, with Disney Junior on a separate stream ID.",
        "expected_audio": "hi",
        "min_height": 720,
        "identity_sources": [
            "github.com/Arivunidhi-S/PersonalPortfolio/mu3/4: exact URL, tvg-id DisneyChannel.in@HD, Disney Channel HD",
            "github.com/rakeshnirzari1/parimaltv/india_working_channels.m3u: exact URL, DisneyChannel.in@HD 1080p and separate Disney International HD",
            "github.com/SajadTroy/openstream/streams/in.m3u: exact URL, DisneyChannel.in@HD 1080p and separate Disney Junior"
        ]
    },


    # 2026-12-03 fresh global/non-BDIX-oriented public-list discoveries.
    # Read-only runner checks. No playlist changes until every channel passes
    # actual media, decode, channel identity, audio-language and Disney HD gates.
    {
        "channel": "Disney HD Hindi",
        "url": "http://cdn.pishow.tv/live/1622/master.m3u8",
        "evidence": "m3u-iptv/live index.m3u labels this exact Pishow endpoint DISNEY CHANNEL HD with tvg-id DISNEY.CHANNEL.in and a separate Disney JR entry; source publishes the ordinary Dalvik UA. Hindi audio and >=720p must be verified from the actual manifest/streams.",
        "expected_audio": "hi",
        "min_height": 720,
        "identity_sources": [
            "github.com/m3u-iptv/live/index.m3u: exact endpoint, DISNEY CHANNEL HD, India channel ID and separate Disney JR entry",
            "github.com/Valon888/radio-app/data/countries/in.json: independent DisneyChannel.in@HD India channel metadata and official Disney Channel logo (its listed stream URL is a different source)"
        ],
        "source_network_note": "Public Pishow CDN hostname; verify globally routable resolution and reject Bangladesh-only/BDIX routing before publication."
    },
    {
        "channel": "Sonic Hindi",
        "url": "http://103.168.18.83/zan/app/live.php?id=815&e=.m3u8",
        "evidence": "imlovekumar/Loves kids M3U exposes this exact Jio ID 815 endpoint as Sonic Hindi with Hindi tvg-language and official Jio logo; verify live media and spoken/metadata language.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/imlovekumar/Loves/kids: exact endpoint, Jio ID 815, Sonic Hindi, Hindi language and official logo",
            "github.com/arshdeep1112/Indian-IPTV/channels/iptv_kids.m3u8: independent Jio ID 815 Sonic Hindi/Hindi mapping and official logo",
            "github.com/Mrlivetv/Fredlix/jiotv.m3u: independent Jio ID 815 Sonic Hindi/Hindi mapping"
        ],
        "source_network_note": "103.168.18.0/24 is announced by AS138246 Netclues Technologies Private Limited, India; not a Bangladesh BDIX ASN.",
        "network_verified_non_bdix": True,
    },
    {
        "channel": "Sonic Bangla",
        "url": "http://103.168.18.83/zan/app/live.php?id=1345&e=.m3u8",
        "evidence": "imlovekumar/Loves kids M3U exposes this exact Jio ID 1345 endpoint as Sonic Bangla with Bengali tvg-language and official Jio logo; verify live media and spoken/metadata language.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/imlovekumar/Loves/kids: exact endpoint, Jio ID 1345, Sonic Bangla, Bengali language and official logo",
            "github.com/arshdeep1112/Indian-IPTV/channels/iptv_kids.m3u8: independent Jio ID 1345 Sonic Bangla/Bengali mapping and official logo",
            "github.com/Mrlivetv/Fredlix/jiotv.m3u: independent Jio ID 1345 Sonic Bangla/Bengali mapping"
        ],
        "source_network_note": "103.168.18.0/24 is announced by AS138246 Netclues Technologies Private Limited, India; not a Bangladesh BDIX ASN.",
        "network_verified_non_bdix": True,
    },
    {
        "channel": "Sonic Hindi",
        "url": "http://144.217.70.181:9587/hin2/SONIC/tracks-v1a1/mono.m3u8",
        "evidence": "Multiple public M3Us publish this exact HLS endpoint as Sonic/Sonic Hindi; this no-token variant is distinct from the optional token=test URL. Verify actual channel/audio before any use.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/Vikassm73/AjaykRepo/Zips/India.m3u: exact HLS endpoint labelled Sonic Nickeloden",
            "github.com/aks2312/OIJ/Jiotry: exact HLS endpoint labelled Sonic Nickeloden",
            "github.com/Sonuiptvnew/Sonuiptvnew/sonuiptvjunennew.m3u: exact HLS endpoint labelled Sonic"
        ],
        "source_network_note": "144.217.70.181 is announced by AS16276 OVH SAS, Canada; globally routed, non-BDIX.",
        "network_verified_non_bdix": True,
    },
    {
        "channel": "Sonic Bangla",
        "url": "https://serverbackupchannel.xyz/jiotvchannel/app/live/1345/Sonic_Bangla/index.m3u8",
        "evidence": "Hasibfy37/Iptv Final.m3u publishes this exact public HLS path as Sonic Bangla; cross-check Jio ID 1345/Bengali and verify the host is not Bangladesh-only before any publication.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/Hasibfy37/Iptv/Final.m3u: exact HLS URL labelled Sonic Bangla",
            "github.com/Developer-Kishor/livetv/channels.m3u: independent Jio ID 1345 Sonic Bangla/Bengali mapping and official logo",
            "github.com/Mrlivetv/Fredlix/jiotv.m3u: independent Jio ID 1345 Sonic Bangla/Bengali mapping"
        ],
        "source_network_note": "Hostname ASN/region must be resolved and verified before publication."
    },
    {
        "channel": "Sonic Hindi",
        "url": "http://madplay.live/hls/jiotv/stream.php?id=815&e=.m3u8",
        "evidence": "HTTP transport variant of the public Jio 815 HLS relay listed by Mrlivetv/Fredlix; HTTPS variant previously failed certificate validation, so this is a separate read-only test and no TLS verification is disabled.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/Mrlivetv/Fredlix/playlist.html: public Jio ID 815 Sonic Hindi relay",
            "github.com/arshdeep1122/Indian-IPTV/channels/iptv_kids.m3u8: independent Jio ID 815 Sonic Hindi/Hindi mapping and official logo"
        ],
        "source_network_note": "Public host; verify globally routable resolution and reject Bangladesh-only/BDIX routing before publication."
    },
    {
        "channel": "Sonic Bangla",
        "url": "http://madplay.live/hls/jiotv/stream.php?id=1345&e=.m3u8",
        "evidence": "HTTP transport variant of the public Jio 1345 HLS relay listed by Mrlivetv/Fredlix; HTTPS variant previously failed certificate validation, so this is a separate read-only test and no TLS verification is disabled.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/Mrlivetv/Fredlix/playlist.html: public Jio ID 1345 Sonic Bangla relay",
            "github.com/arshdeep1122/Indian-IPTV/channels/iptv_kids.m3u8: independent Jio ID 1345 Sonic Bangla/Bengali mapping and official logo"
        ],
        "source_network_note": "Public host; verify globally routable resolution and reject Bangladesh-only/BDIX routing before publication."
    },


    {
        "channel": "Sonic Bangla",
        "url": "http://103.139.171.5:5001/jiotvplus/live.php?c=Sonic_Bangla&q=800&e=.m3u8",
        "evidence": "Sonuiptvnew and Iptvbdfree publish this exact public Jio relay as Sonic_Bangla; Jio ID 1345 independently maps to Sonic Bangla/Bengali.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/Sonuiptvnew/Sonuiptvnew/sonuiptvjunennew.m3u: exact endpoint labelled Sonic_Bangla",
            "github.com/Iptvbdfree/DHAKA-FLIX/Tv.m3u: exact endpoint independently labelled Sonic_Bangla",
            "github.com/Developer-Kishor/livetv/channels.m3u: independent Jio ID 1345 Sonic Bangla/Bengali mapping"
        ],
        "source_network_note": "103.139.171.0/24 is announced by AS138311 Limerick Technologies Pvt Ltd, India; non-BDIX.",
        "network_verified_non_bdix": True,
    },


    # Additional public Jio-relay candidates discovered from independent M3U indexes on 2026-12-03.
    {
        "channel": "Sonic Hindi",
        "url": "http://techmaxlive.ml/live.php?c=sonic_Hindi&q=1200&e=junk.m3u8",
        "evidence": "rudrow/iptv shima M3U publishes this exact Jio 815 endpoint as Sonic Hindi; cross-check the channel ID and Hindi language against independent Jio mappings.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/rudrow/iptv/shima: exact endpoint labelled Sonic Hindi with official Jio logo",
            "github.com/Developer-Kishor/livetv/channels.m3u: independent Jio ID 815 Sonic Hindi/Hindi mapping"
        ],
        "source_network_note": "Resolve hostname and verify globally routed non-BDIX ASN before publication."
    },
    {
        "channel": "Sonic Hindi",
        "url": "https://servertv.ml/JIO/live.php?c=sonic_Hindi&q=600&e=junk.m3u8",
        "evidence": "prasanthsnk/tv JIO480 M3U publishes this exact Jio 815 endpoint with Hindi language and official logo.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/prasanthsnk/tv/JIO480.m3u: exact endpoint, Jio ID 815, Sonic Hindi and Hindi language",
            "github.com/theForg8/SomethingOrdinary/Check.m3u: independent Jio ID 815 Sonic Hindi/Hindi mapping"
        ],
        "source_network_note": "Resolve hostname and verify globally routed non-BDIX ASN before publication."
    },
    {
        "channel": "Sonic Bangla",
        "url": "https://servertv.ml/JIO/live.php?c=Sonic_Bangla&q=600&e=junk.m3u8",
        "evidence": "prasanthsnk/tv JIO480 M3U publishes this exact Jio 1345 endpoint with Bengali language and official logo.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/prasanthsnk/tv/JIO480.m3u: exact endpoint, Jio ID 1345, Sonic Bangla and Bengali language",
            "github.com/Developer-Kishor/livetv/channels.m3u: independent Jio ID 1345 Sonic Bangla/Bengali mapping"
        ],
        "source_network_note": "Resolve hostname and verify globally routed non-BDIX ASN before publication."
    },
    {
        "channel": "Sonic Hindi",
        "url": "http://jio.shikaritv.tk/jio/live.php?c=sonic_Hindi&q=1200&e=.m3u8",
        "evidence": "theForg8/SomethingOrdinary Check.m3u publishes this exact Jio ID 815 endpoint as Sonic Hindi with Hindi language and official logo.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/theForg8/SomethingOrdinary/Check.m3u: exact endpoint, Jio ID 815, Hindi language and official logo",
            "github.com/Developer-Kishor/livetv/channels.m3u: independent Jio ID 815 Sonic Hindi/Hindi mapping"
        ],
        "source_network_note": "Resolve hostname and verify globally routed non-BDIX ASN before publication."
    },
    {
        "channel": "Sonic Bangla",
        "url": "http://jio.shikaritv.tk/jio/live.php?c=Sonic_Bangla&q=1200&e=.m3u8",
        "evidence": "theForg8/SomethingOrdinary Check.m3u publishes this exact Jio ID 1345 endpoint as Sonic Bangla with Bengali language and official logo.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/theForg8/SomethingOrdinary/Check.m3u: exact endpoint, Jio ID 1345, Bengali language and official logo",
            "github.com/Developer-Kishor/livetv/channels.m3u: independent Jio ID 1345 Sonic Bangla/Bengali mapping"
        ],
        "source_network_note": "Resolve hostname and verify globally routed non-BDIX ASN before publication."
    },
    {
        "channel": "Sonic Hindi",
        "url": "https://tv.googledrivelinks.com/live.php?c=sonic_Hindi&q=800&e=.m3u8",
        "evidence": "r0m35h/main iptv.m3u publishes this exact endpoint as Sonic Hindi; verify spoken language and Jio channel identity.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/r0m35h/main/iptv.m3u: exact endpoint labelled Sonic Hindi",
            "github.com/theForg8/SomethingOrdinary/Check.m3u: independent Jio ID 815 Sonic Hindi/Hindi mapping"
        ],
        "source_network_note": "Resolve hostname and verify globally routed non-BDIX ASN before publication."
    },
    {
        "channel": "Sonic Bangla",
        "url": "https://tv.googledrivelinks.com/live.php?c=Sonic_Banglai&q=800&e=.m3u8",
        "evidence": "r0m35h/main iptv.m3u publishes this exact endpoint as Sonic Bangla (source spelling Sonic_Banglai); verify spoken language and Jio channel identity.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/r0m35h/main/iptv.m3u: exact endpoint labelled Sonic Bangla",
            "github.com/Developer-Kishor/livetv/channels.m3u: independent Jio ID 1345 Sonic Bangla/Bengali mapping"
        ],
        "source_network_note": "Resolve hostname and verify globally routed non-BDIX ASN before publication."
    },
    {
        "channel": "Sonic Bangla",
        "url": "https://tv.googledrivelinks.com/live.php?c=Sonic_Bangla&q=1200&e=junk.m3u8",
        "evidence": "Nafis495/iptv WOW M3U publishes this exact Jio ID 1345 endpoint with Bengali language and official logo.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/Nafis495/iptv/WOW: exact endpoint, Jio ID 1345, Sonic Bangla and Bengali language",
            "github.com/Developer-Kishor/livetv/channels.m3u: independent Jio ID 1345 Sonic Bangla/Bengali mapping"
        ],
        "source_network_note": "Resolve hostname and verify globally routed non-BDIX ASN before publication."
    },
    {
        "channel": "Sonic Hindi",
        "url": "https://tv.freeseries.eu.org/live.php?c=sonic_Hindi&q=1200&e=junk.m3u8",
        "evidence": "sudiptobd2/jio DENVERIPTV MIX 2 M3U publishes this exact Jio ID 815 endpoint with Hindi language and official logo.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/sudiptobd2/jio/DENVERIPTV MIX 2.m3u: exact endpoint, Jio ID 815, Sonic Hindi and Hindi language",
            "github.com/theForg8/SomethingOrdinary/Check.m3u: independent Jio ID 815 Sonic Hindi/Hindi mapping"
        ],
        "source_network_note": "Resolve hostname and verify globally routed non-BDIX ASN before publication."
    },
    {
        "channel": "Sonic Bangla",
        "url": "https://tv.freeseries.eu.org/live.php?c=Sonic_Bangla&q=1200&e=junk.m3u8",
        "evidence": "sudiptobd2/jio DENVERIPTV MIX 2 M3U publishes this exact Jio ID 1345 endpoint with Bengali language and official logo.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/sudiptobd2/jio/DENVERIPTV MIX 2.m3u: exact endpoint, Jio ID 1345, Sonic Bangla and Bengali language",
            "github.com/Developer-Kishor/livetv/channels.m3u: independent Jio ID 1345 Sonic Bangla/Bengali mapping"
        ],
        "source_network_note": "Resolve hostname and verify globally routed non-BDIX ASN before publication."
    },
    {
        "channel": "Disney HD Hindi",
        "url": "https://cdn.pishow.tv/live/1622/master.m3u8",
        "evidence": "HTTPS transport variant of the exact Pishow Disney Channel HD India endpoint published in m3u-iptv/live; same channel identity evidence, with Hindi audio and >=720p still required.",
        "expected_audio": "hi",
        "min_height": 720,
        "identity_sources": [
            "github.com/m3u-iptv/live/index.m3u: exact HTTP endpoint, DISNEY CHANNEL HD, India channel ID and separate Disney JR entry",
            "github.com/Valon888/radio-app/data/countries/in.json: independent DisneyChannel.in@HD India channel metadata and official Disney Channel logo"
        ],
        "source_network_note": "Public Pishow CDN hostname; verify globally routable resolution and reject Bangladesh-only/BDIX routing before publication."
    },
    {
        "channel": "Disney HD Hindi",
        "url": "https://cdn.pishow.tv/ott/live/1622/master.m3u8",
        "evidence": "Alternate PiShow OTT path hypothesis for the same channel ID 1622; test only, never publish without manifest identity, Hindi audio and >=720p proof.",
        "expected_audio": "hi",
        "min_height": 720,
        "identity_sources": [
            "github.com/m3u-iptv/live/index.m3u: DISNEY CHANNEL HD, India channel ID and separate Disney JR entry",
            "github.com/Valon888/radio-app/data/countries/in.json: independent DisneyChannel.in@HD India channel metadata and official logo"
        ],
        "source_network_note": "Public Pishow CDN hostname; verify globally routable resolution and reject Bangladesh-only/BDIX routing before publication."
    },
    {
        "channel": "Sonic Bangla",
        "url": "https://jioplaylistdown.yecic62314.workers.dev/live.m3u8?id=1345",
        "evidence": "A public 2026 M3U gist labels this exact Cloudflare Worker URL Sonic Bangla; Jio ID 1345 is independently mapped to Sonic Bangla/Bengali with the official Jio logo. The worker is a relay, so validate its returned manifest and segments rather than trusting the label.",
        "expected_audio": "bn",
        "identity_sources": [
            "gist.github.com/bdrajgaming654-byte/ea6e9c0920c99ecaf2fe454336462d6a: exact worker URL labelled Sonic Bangla",
            "github.com/Developer-Kishor/livetv/channels.m3u: independent Jio ID 1345 Sonic Bangla/Bengali mapping",
            "github.com/Mrlivetv/Fredlix/jiotv.m3u: independent Jio ID 1345 Sonic Bangla/Bengali mapping"
        ],
        "source_network_note": "Cloudflare Workers edge is globally routed; verify returned media-segment host/path does not expose a Bangladesh-only/BDIX origin before publication."
    },


    {
        "channel": "Disney HD Hindi",
        "url": "https://cdn-2.pishow.tv/live/1622/master.m3u8",
        "evidence": "Alternate public PiShow CDN host for channel ID 1622, derived from the same exact Disney Channel HD India M3U mapping; test-only until the actual feed proves Hindi audio and >=720p.",
        "expected_audio": "hi",
        "min_height": 720,
        "identity_sources": [
            "github.com/m3u-iptv/live/index.m3u: exact PiShow channel ID 1622 labelled DISNEY CHANNEL HD, India channel ID and separate Disney JR entry",
            "github.com/Valon888/radio-app/data/countries/in.json: independent DisneyChannel.in@HD India channel metadata and official Disney Channel logo"
        ],
        "source_network_note": "Alternate PiShow CDN host; resolve IP/ASN and verify globally routed non-BDIX before publication."
    },
    {
        "channel": "Disney HD Hindi",
        "url": "https://cdn-4.pishow.tv/live/1622/master.m3u8",
        "evidence": "Alternate public PiShow CDN host for channel ID 1622, derived from the same exact Disney Channel HD India M3U mapping; test-only until the actual feed proves Hindi audio and >=720p.",
        "expected_audio": "hi",
        "min_height": 720,
        "identity_sources": [
            "github.com/m3u-iptv/live/index.m3u: exact PiShow channel ID 1622 labelled DISNEY CHANNEL HD, India channel ID and separate Disney JR entry",
            "github.com/Valon888/radio-app/data/countries/in.json: independent DisneyChannel.in@HD India channel metadata and official Disney Channel logo"
        ],
        "source_network_note": "Alternate PiShow CDN host; resolve IP/ASN and verify globally routed non-BDIX before publication."
    },


    {
        "channel": "Sonic Hindi",
        "url": "https://homair-tv-production.up.railway.app/api/play/SONIC.m3u8",
        "evidence": "farhad04/LiveTv-m3u public playlist publishes this exact endpoint as SONIC and supplies the YuppTV Referer; cross-check Jio ID 815 Hindi mapping and verify actual speech/channel.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/farhad04/LiveTv-m3u/KB Live Tv 121 Channel v1.2.m3u: exact endpoint labelled SONIC with source-provided YuppTV Referer",
            "github.com/Developer-Kishor/livetv/channels.m3u: independent Jio ID 815 Sonic Hindi/Hindi mapping",
            "github.com/theForg8/SomethingOrdinary/Check.m3u: independent Jio ID 815 Sonic Hindi/Hindi mapping"
        ],
        "source_network_note": "Railway.app public host; verify resolved IP and returned media-segment host are globally routed and non-BDIX before publication."
    },
    {
        "channel": "Sonic Hindi",
        "url": "https://homair-tv-production.up.railway.app/api/play/Sonic%20(576p).m3u8",
        "evidence": "farhad04/LiveTv-m3u public playlist publishes this exact 576p Sonic endpoint and supplies the YuppTV Referer; test whether it is the Hindi Sonic feed, not a generic or alternate-language Sonic channel.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/farhad04/LiveTv-m3u/KB Live Tv 121 Channel v1.2.m3u: exact endpoint labelled Sonic (576p) with source-provided YuppTV Referer",
            "github.com/Developer-Kishor/livetv/channels.m3u: independent Jio ID 815 Sonic Hindi/Hindi mapping",
            "github.com/theForg8/SomethingOrdinary/Check.m3u: independent Jio ID 815 Sonic Hindi/Hindi mapping"
        ],
        "source_network_note": "Railway.app public host; verify resolved IP and returned media-segment host are globally routed and non-BDIX before publication."
    },


    {
        "channel": "Sonic Hindi",
        "url": "http://live.balajibroadband.com:3500/live/815.m3u8",
        "evidence": "moajzimofficials public M3U lists this exact URL among alternatives under 112.SONIC; Jio ID 815 independently maps to Sonic Hindi/Hindi. Verify actual stream and language.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/moajzim47/moajzimofficials/It's-Unique-Hexa-MoAj-STREAMZ-PLAY.M3U: exact URL listed under 112.SONIC",
            "github.com/Developer-Kishor/livetv/channels.m3u: independent Jio ID 815 Sonic Hindi/Hindi mapping",
            "github.com/theForg8/SomethingOrdinary/Check.m3u: independent Jio ID 815 Sonic Hindi/Hindi mapping"
        ],
        "source_network_note": "Balaji Broadband is a Mumbai, India ISP (AS134047); verify live subdomain resolves within its India ASN before publication."
    },
    {
        "channel": "Sonic Bangla",
        "url": "http://live.balajibroadband.com:3500/live/1345.m3u8",
        "evidence": "SM-IPTV and independent public M3Us publish this exact URL as Sonic Bangla with its official logo; Jio ID 1345 independently maps to Bengali Sonic Bangla.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/sm-monirulislam/SM-IPTV/Cartoon.m3u: exact URL labelled Sonic Bangla with official logo",
            "github.com/robiroy11/My-iptv/m3u: exact URL independently labelled Sonic Bangla",
            "github.com/Developer-Kishor/livetv/channels.m3u: independent Jio ID 1345 Sonic Bangla/Bengali mapping"
        ],
        "source_network_note": "Balaji Broadband is a Mumbai, India ISP (AS134047); verify live subdomain resolves within its India ASN before publication."
    },

    {"channel": "Disney HD Hindi", "url": "https://stream.kliv.in/ROPX/opp233/167551.m3u8", "evidence": "Independent public M3U sources map OPPLEX/Tata channel ID 167551 to Disney HD / Disney Channel India and list Disney Junior separately; actual Hindi audio and >=720p must still be verified from this exact feed.", "expected_audio": "hi", "identity_sources": ["github.com/moajzim47/moajzimofficials/It's-Unique-Hexa-MoAj-STREAMZ-PLAY.M3U: OPPLEX/Tata channel ID 167551 labelled DISNEY HD", "github.com/rbhanwala/tv/tv.html: independent channel ID 167551 mapping labelled Disney Channel India, separate from Disney Junior", "github.com/Mehedihasandipu31/Mehediiptv/FreeIptv.m3u: independent OPPLEX ID 167551 mapping labelled Disney HD", "github.com/Valon888/radio-app/data/countries/in.json: independent DisneyChannel.in@HD India EPG identity and official Disney logo"], "min_height": 720, "source_network_note": "Resolve manifest and media-segment hosts; require globally routed non-BDIX ASN evidence before publication."},
    {"channel": "Disney HD Hindi", "url": "https://stream.kliv.in/nex/oppx2_167551.m3u8", "evidence": "Independent public M3U sources map OPPLEX/Tata channel ID 167551 to Disney HD / Disney Channel India and list Disney Junior separately; actual Hindi audio and >=720p must still be verified from this exact feed.", "expected_audio": "hi", "identity_sources": ["github.com/moajzim47/moajzimofficials/It's-Unique-Hexa-MoAj-STREAMZ-PLAY.M3U: OPPLEX/Tata channel ID 167551 labelled DISNEY HD", "github.com/rbhanwala/tv/tv.html: independent channel ID 167551 mapping labelled Disney Channel India, separate from Disney Junior", "github.com/Mehedihasandipu31/Mehediiptv/FreeIptv.m3u: independent OPPLEX ID 167551 mapping labelled Disney HD", "github.com/Valon888/radio-app/data/countries/in.json: independent DisneyChannel.in@HD India EPG identity and official Disney logo"], "min_height": 720, "source_network_note": "Resolve manifest and media-segment hosts; require globally routed non-BDIX ASN evidence before publication."},
    {"channel": "Disney HD Hindi", "url": "https://hls-coolxtream.vercel.app/channel/167551&format=.m3u8", "evidence": "Independent public M3U sources map OPPLEX/Tata channel ID 167551 to Disney HD / Disney Channel India and list Disney Junior separately; actual Hindi audio and >=720p must still be verified from this exact feed.", "expected_audio": "hi", "identity_sources": ["github.com/moajzim47/moajzimofficials/It's-Unique-Hexa-MoAj-STREAMZ-PLAY.M3U: OPPLEX/Tata channel ID 167551 labelled DISNEY HD", "github.com/rbhanwala/tv/tv.html: independent channel ID 167551 mapping labelled Disney Channel India, separate from Disney Junior", "github.com/Mehedihasandipu31/Mehediiptv/FreeIptv.m3u: independent OPPLEX ID 167551 mapping labelled Disney HD", "github.com/Valon888/radio-app/data/countries/in.json: independent DisneyChannel.in@HD India EPG identity and official Disney logo"], "min_height": 720, "source_network_note": "Resolve manifest and media-segment hosts; require globally routed non-BDIX ASN evidence before publication."},
    {"channel": "Disney HD Hindi", "url": "https://xfireflix.fun/opflix/stream.php?id=167551&e=.m3u8", "evidence": "Independent public M3U sources map OPPLEX/Tata channel ID 167551 to Disney HD / Disney Channel India and list Disney Junior separately; actual Hindi audio and >=720p must still be verified from this exact feed.", "expected_audio": "hi", "identity_sources": ["github.com/moajzim47/moajzimofficials/It's-Unique-Hexa-MoAj-STREAMZ-PLAY.M3U: OPPLEX/Tata channel ID 167551 labelled DISNEY HD", "github.com/rbhanwala/tv/tv.html: independent channel ID 167551 mapping labelled Disney Channel India, separate from Disney Junior", "github.com/Mehedihasandipu31/Mehediiptv/FreeIptv.m3u: independent OPPLEX ID 167551 mapping labelled Disney HD", "github.com/Valon888/radio-app/data/countries/in.json: independent DisneyChannel.in@HD India EPG identity and official Disney logo"], "min_height": 720, "source_network_note": "Resolve manifest and media-segment hosts; require globally routed non-BDIX ASN evidence before publication."},
    {"channel": "Disney HD Hindi", "url": "https://xfireflix.fun/file/opplex/stream.m3u8?id=167551&e=.m3u8", "evidence": "Independent public M3U sources map OPPLEX/Tata channel ID 167551 to Disney HD / Disney Channel India and list Disney Junior separately; actual Hindi audio and >=720p must still be verified from this exact feed.", "expected_audio": "hi", "identity_sources": ["github.com/moajzim47/moajzimofficials/It's-Unique-Hexa-MoAj-STREAMZ-PLAY.M3U: OPPLEX/Tata channel ID 167551 labelled DISNEY HD", "github.com/rbhanwala/tv/tv.html: independent channel ID 167551 mapping labelled Disney Channel India, separate from Disney Junior", "github.com/Mehedihasandipu31/Mehediiptv/FreeIptv.m3u: independent OPPLEX ID 167551 mapping labelled Disney HD", "github.com/Valon888/radio-app/data/countries/in.json: independent DisneyChannel.in@HD India EPG identity and official Disney logo"], "min_height": 720, "source_network_note": "Resolve manifest and media-segment hosts; require globally routed non-BDIX ASN evidence before publication."},
    {"channel": "Disney HD Hindi", "url": "https://xfireflix.my.id/Op.m3u8/?id=167551&e=.m3u8", "evidence": "Independent public M3U sources map OPPLEX/Tata channel ID 167551 to Disney HD / Disney Channel India and list Disney Junior separately; actual Hindi audio and >=720p must still be verified from this exact feed.", "expected_audio": "hi", "identity_sources": ["github.com/moajzim47/moajzimofficials/It's-Unique-Hexa-MoAj-STREAMZ-PLAY.M3U: OPPLEX/Tata channel ID 167551 labelled DISNEY HD", "github.com/rbhanwala/tv/tv.html: independent channel ID 167551 mapping labelled Disney Channel India, separate from Disney Junior", "github.com/Mehedihasandipu31/Mehediiptv/FreeIptv.m3u: independent OPPLEX ID 167551 mapping labelled Disney HD", "github.com/Valon888/radio-app/data/countries/in.json: independent DisneyChannel.in@HD India EPG identity and official Disney logo"], "min_height": 720, "source_network_note": "Resolve manifest and media-segment hosts; require globally routed non-BDIX ASN evidence before publication."},
    {"channel": "Disney HD Hindi", "url": "https://restream-bay.vercel.app/?id=167551&e=.m3u8", "evidence": "Independent public M3U sources map OPPLEX/Tata channel ID 167551 to Disney HD / Disney Channel India and list Disney Junior separately; actual Hindi audio and >=720p must still be verified from this exact feed.", "expected_audio": "hi", "identity_sources": ["github.com/moajzim47/moajzimofficials/It's-Unique-Hexa-MoAj-STREAMZ-PLAY.M3U: OPPLEX/Tata channel ID 167551 labelled DISNEY HD", "github.com/rbhanwala/tv/tv.html: independent channel ID 167551 mapping labelled Disney Channel India, separate from Disney Junior", "github.com/Mehedihasandipu31/Mehediiptv/FreeIptv.m3u: independent OPPLEX ID 167551 mapping labelled Disney HD", "github.com/Valon888/radio-app/data/countries/in.json: independent DisneyChannel.in@HD India EPG identity and official Disney logo"], "min_height": 720, "source_network_note": "Resolve manifest and media-segment hosts; require globally routed non-BDIX ASN evidence before publication."},
    {"channel": "Disney HD Hindi", "url": "https://restream-tau.vercel.app/chuchhi?id=167551&format=.m3u8", "evidence": "Independent public M3U sources map OPPLEX/Tata channel ID 167551 to Disney HD / Disney Channel India and list Disney Junior separately; actual Hindi audio and >=720p must still be verified from this exact feed.", "expected_audio": "hi", "identity_sources": ["github.com/moajzim47/moajzimofficials/It's-Unique-Hexa-MoAj-STREAMZ-PLAY.M3U: OPPLEX/Tata channel ID 167551 labelled DISNEY HD", "github.com/rbhanwala/tv/tv.html: independent channel ID 167551 mapping labelled Disney Channel India, separate from Disney Junior", "github.com/Mehedihasandipu31/Mehediiptv/FreeIptv.m3u: independent OPPLEX ID 167551 mapping labelled Disney HD", "github.com/Valon888/radio-app/data/countries/in.json: independent DisneyChannel.in@HD India EPG identity and official Disney logo"], "min_height": 720, "source_network_note": "Resolve manifest and media-segment hosts; require globally routed non-BDIX ASN evidence before publication."},
    {"channel": "Disney HD Hindi", "url": "https://allinonereborn.online/opplex/live8.php?id=167551&format=.m3u8", "evidence": "Independent public M3U sources map OPPLEX/Tata channel ID 167551 to Disney HD / Disney Channel India and list Disney Junior separately; actual Hindi audio and >=720p must still be verified from this exact feed.", "expected_audio": "hi", "identity_sources": ["github.com/moajzim47/moajzimofficials/It's-Unique-Hexa-MoAj-STREAMZ-PLAY.M3U: OPPLEX/Tata channel ID 167551 labelled DISNEY HD", "github.com/rbhanwala/tv/tv.html: independent channel ID 167551 mapping labelled Disney Channel India, separate from Disney Junior", "github.com/Mehedihasandipu31/Mehediiptv/FreeIptv.m3u: independent OPPLEX ID 167551 mapping labelled Disney HD", "github.com/Valon888/radio-app/data/countries/in.json: independent DisneyChannel.in@HD India EPG identity and official Disney logo"], "min_height": 720, "source_network_note": "Resolve manifest and media-segment hosts; require globally routed non-BDIX ASN evidence before publication."},
    {"channel": "Disney HD Hindi", "url": "https://fifabd.site/OPLLXz/play.m3u8?id=167551&", "evidence": "Independent public M3U sources map OPPLEX/Tata channel ID 167551 to Disney HD / Disney Channel India and list Disney Junior separately; actual Hindi audio and >=720p must still be verified from this exact feed.", "expected_audio": "hi", "identity_sources": ["github.com/moajzim47/moajzimofficials/It's-Unique-Hexa-MoAj-STREAMZ-PLAY.M3U: OPPLEX/Tata channel ID 167551 labelled DISNEY HD", "github.com/rbhanwala/tv/tv.html: independent channel ID 167551 mapping labelled Disney Channel India, separate from Disney Junior", "github.com/Mehedihasandipu31/Mehediiptv/FreeIptv.m3u: independent OPPLEX ID 167551 mapping labelled Disney HD", "github.com/Valon888/radio-app/data/countries/in.json: independent DisneyChannel.in@HD India EPG identity and official Disney logo"], "min_height": 720, "source_network_note": "Resolve manifest and media-segment hosts; require globally routed non-BDIX ASN evidence before publication."},
    {"channel": "Disney HD Hindi", "url": "https://ranapk.online/OPPLEX/RANAPK8/play.php?id=167551&format=.m3u8", "evidence": "Independent public M3U sources map OPPLEX/Tata channel ID 167551 to Disney HD / Disney Channel India and list Disney Junior separately; actual Hindi audio and >=720p must still be verified from this exact feed.", "expected_audio": "hi", "identity_sources": ["github.com/moajzim47/moajzimofficials/It's-Unique-Hexa-MoAj-STREAMZ-PLAY.M3U: OPPLEX/Tata channel ID 167551 labelled DISNEY HD", "github.com/rbhanwala/tv/tv.html: independent channel ID 167551 mapping labelled Disney Channel India, separate from Disney Junior", "github.com/Mehedihasandipu31/Mehediiptv/FreeIptv.m3u: independent OPPLEX ID 167551 mapping labelled Disney HD", "github.com/Valon888/radio-app/data/countries/in.json: independent DisneyChannel.in@HD India EPG identity and official Disney logo"], "min_height": 720, "source_network_note": "Resolve manifest and media-segment hosts; require globally routed non-BDIX ASN evidence before publication."},
    {"channel": "Sonic Hindi", "url": "https://the-nayeemparvez.xyz/jiotvnew/app/play.php?id=815&e=.m3u8", "evidence": "Exact Jio ID 815 source from niptv/tvtelugu.github.io/playlist/jio.html; Public Jio playlist exposes exact channel ID 815 as Sonic Hindi with Hindi language and official Jio logo; independently cross-check ID 815 and verify live HLS media/audio.", "expected_audio": "hi", "identity_sources": ["github.com/niptv/tvtelugu.github.io/playlist/jio.html: exact Jio ID 815, Sonic Hindi, tvg-language Hindi and official Jio logo", "github.com/Developer-Kishor/livetv/channels.m3u: independent Jio ID 815 Sonic Hindi/Hindi mapping", "github.com/Mrlivetv/Fredlix/jiotv.m3u: independent Jio ID 815 Sonic Hindi/Hindi mapping"], "source_network_note": "Resolve manifest and media-segment hosts; require globally routed non-BDIX ASN evidence before publication."},
    {"channel": "Sonic Hindi", "url": "https://holmes-highs-heather-img.trycloudflare.com/app/live.php?id=815&e=.m3u8", "evidence": "Exact Jio ID 815 source from appplaylist/hls/jioffeb.m3u; Public Jio playlist exposes exact channel ID 815 as Sonic Hindi with Hindi language and official Jio logo; independently cross-check ID 815 and verify live HLS media/audio.", "expected_audio": "hi", "identity_sources": ["github.com/niptv/tvtelugu.github.io/playlist/jio.html: exact Jio ID 815, Sonic Hindi, tvg-language Hindi and official Jio logo", "github.com/Developer-Kishor/livetv/channels.m3u: independent Jio ID 815 Sonic Hindi/Hindi mapping", "github.com/Mrlivetv/Fredlix/jiotv.m3u: independent Jio ID 815 Sonic Hindi/Hindi mapping"], "source_network_note": "Resolve manifest and media-segment hosts; require globally routed non-BDIX ASN evidence before publication."},
    {"channel": "Sonic Hindi", "url": "http://103.139.171.5:5001/jiotvplus/live.php?c=sonic_Hindi&q=800&e=.m3u8", "evidence": "New alternate path on the India-ASN relay; exact Sonic Hindi Jio 815 label in public M3U sources; Public Jio playlist exposes exact channel ID 815 as Sonic Hindi with Hindi language and official Jio logo; independently cross-check ID 815 and verify live HLS media/audio.", "expected_audio": "hi", "identity_sources": ["github.com/niptv/tvtelugu.github.io/playlist/jio.html: exact Jio ID 815, Sonic Hindi, tvg-language Hindi and official Jio logo", "github.com/Developer-Kishor/livetv/channels.m3u: independent Jio ID 815 Sonic Hindi/Hindi mapping", "github.com/Mrlivetv/Fredlix/jiotv.m3u: independent Jio ID 815 Sonic Hindi/Hindi mapping"], "source_network_note": "Resolve manifest and media-segment hosts; require globally routed non-BDIX ASN evidence before publication."},
    {"channel": "Sonic Bangla", "url": "https://the-nayeemparvez.xyz/jiotvnew/app/play.php?id=1345&e=.m3u8", "evidence": "Exact Jio ID 1345 source from niptv/tvtelugu.github.io/playlist/jio.html; Public Jio playlist exposes exact channel ID 1345 as Sonic Bangla with Bengali language and official Jio logo; independently cross-check ID 1345 and verify live HLS media/audio.", "expected_audio": "bn", "identity_sources": ["github.com/niptv/tvtelugu.github.io/playlist/jio.html: exact Jio ID 1345, Sonic Bangla, tvg-language Bengali and official Jio logo", "github.com/Developer-Kishor/livetv/channels.m3u: independent Jio ID 1345 Sonic Bangla/Bengali mapping", "github.com/Mrlivetv/Fredlix/jiotv.m3u: independent Jio ID 1345 Sonic Bangla/Bengali mapping"], "source_network_note": "Resolve manifest and media-segment hosts; require globally routed non-BDIX ASN evidence before publication."},
    {"channel": "Sonic Bangla", "url": "https://holmes-highs-heather-img.trycloudflare.com/app/live.php?id=1345&e=.m3u8", "evidence": "Exact Jio ID 1345 source from appplaylist/hls/jioffeb.m3u; Public Jio playlist exposes exact channel ID 1345 as Sonic Bangla with Bengali language and official Jio logo; independently cross-check ID 1345 and verify live HLS media/audio.", "expected_audio": "bn", "identity_sources": ["github.com/niptv/tvtelugu.github.io/playlist/jio.html: exact Jio ID 1345, Sonic Bangla, tvg-language Bengali and official Jio logo", "github.com/Developer-Kishor/livetv/channels.m3u: independent Jio ID 1345 Sonic Bangla/Bengali mapping", "github.com/Mrlivetv/Fredlix/jiotv.m3u: independent Jio ID 1345 Sonic Bangla/Bengali mapping"], "source_network_note": "Resolve manifest and media-segment hosts; require globally routed non-BDIX ASN evidence before publication."},
    {"channel": "Sonic Bangla", "url": "https://ott.bingebd.com/live/ngrp:sonic_all/Live-TV™.m3u8", "evidence": "Public BingeBD M3U sources expose the exact sonic_all feed as Sonic / Sonic (Bangla) with the official Sonic logo; verify Bengali audio and non-BDIX origin.", "expected_audio": "bn", "identity_sources": ["github.com/Shetara/ab/Web-Tv: BingeBD Sonic feed with official Sonic logo", "github.com/lolz1990/my/bngbd: exact sonic_all HLS URL explicitly labelled Sonic (Bangla)", "github.com/skmasum98/IPTV/myiptv.m3u8: independent Sonic Bangla feed under same BingeBD provider"], "source_network_note": "Resolve Binge manifest and segment hosts; confirm the route is globally accessible and not BDIX-only before publication."},
    {"channel": "Sonic Bangla", "url": "https://ott.bingebd.com/live/ngrp:sonic_all/chunklist.m3u8", "evidence": "Public BingeBD M3U sources expose the exact sonic_all feed as Sonic / Sonic (Bangla) with the official Sonic logo; verify Bengali audio and non-BDIX origin.", "expected_audio": "bn", "identity_sources": ["github.com/Shetara/ab/Web-Tv: BingeBD Sonic feed with official Sonic logo", "github.com/lolz1990/my/bngbd: exact sonic_all HLS URL explicitly labelled Sonic (Bangla)", "github.com/skmasum98/IPTV/myiptv.m3u8: independent Sonic Bangla feed under same BingeBD provider"], "source_network_note": "Resolve Binge manifest and segment hosts; confirm the route is globally accessible and not BDIX-only before publication."},
    {"channel": "Sonic Bangla", "url": "http://ott.bingebd.com/live/ngrp:sonic_all/Live-TV™.m3u8", "evidence": "Public BingeBD M3U sources expose the exact sonic_all feed as Sonic / Sonic (Bangla) with the official Sonic logo; verify Bengali audio and non-BDIX origin.", "expected_audio": "bn", "identity_sources": ["github.com/Shetara/ab/Web-Tv: BingeBD Sonic feed with official Sonic logo", "github.com/lolz1990/my/bngbd: exact sonic_all HLS URL explicitly labelled Sonic (Bangla)", "github.com/skmasum98/IPTV/myiptv.m3u8: independent Sonic Bangla feed under same BingeBD provider"], "source_network_note": "Resolve Binge manifest and segment hosts; confirm the route is globally accessible and not BDIX-only before publication."},
    {"channel": "Sonic Bangla", "url": "http://ott.bingebd.com/live/ngrp:sonic_all/chunklist.m3u8", "evidence": "Public BingeBD M3U sources expose the exact sonic_all feed as Sonic / Sonic (Bangla) with the official Sonic logo; verify Bengali audio and non-BDIX origin.", "expected_audio": "bn", "identity_sources": ["github.com/Shetara/ab/Web-Tv: BingeBD Sonic feed with official Sonic logo", "github.com/lolz1990/my/bngbd: exact sonic_all HLS URL explicitly labelled Sonic (Bangla)", "github.com/skmasum98/IPTV/myiptv.m3u8: independent Sonic Bangla feed under same BingeBD provider"], "source_network_note": "Resolve Binge manifest and segment hosts; confirm the route is globally accessible and not BDIX-only before publication."},
    {
        "channel": "Disney HD Hindi",
        "url": "https://port.denver1769.fun/oplx5.m3u8?id=167551",
        "evidence": "moajzim47/moajzimofficials public M3U lists OPPLEX ID 167551 as DISNEY HD and explicitly supplies User-Agent Denver1769; verify actual India identity, Hindi audio, >=720p and non-BDIX media origin.",
        "expected_audio": "hi",
        "min_height": 720,
        "identity_sources": [
            "github.com/moajzim47/moajzimofficials/It's-Unique-Hexa-MoAj-STREAMZ-PLAY.M3U: exact ID 167551 Disney HD mapping and source-published Denver1769 UA",
            "github.com/rbhanwala/tv/tv.html: independent OPPLEX ID 167551 labelled Disney Channel India, separate from Junior",
            "github.com/Valon888/radio-app/data/countries/in.json: independent DisneyChannel.in@HD India EPG identity"
        ],
        "source_network_note": "Resolve manifest and media hosts; require globally routed non-BDIX ASN evidence before publication."
    },
    {
        "channel": "Disney HD Hindi",
        "url": "https://feed.play.mv/live/10005200/QjZ4g9TmAa/master.m3u8",
        "evidence": "Multiple independent public M3U sources label the exact Play.mv feed Disney Channel (Hindi); one source also labels Disney Channel HD. Require actual India channel identity, Hindi audio, >=720p master and readable media segment.",
        "expected_audio": "hi",
        "min_height": 720,
        "identity_sources": [
            "github.com/tipslab/indian-bangla-iptv/premium-fhd.m3u: Disney Channel (Hindi), exact Play.mv URL",
            "github.com/Sonuiptvnew/Sonuiptvnew/Sonuiptvfree: Disnep Channel exact Play.mv URL",
            "github.com/365tv/365tv.github.io/scripts/m3ugrabber.py: Disney Channel HD exact Play.mv URL, UA specified"
        ]
    },
    {
        "channel": "Disney HD Hindi",
        "url": "https://feed.play.mv/live/10005200/QjZ4g9TmAa/1.m3u8",
        "evidence": "Independent public M3U lists label this Play.mv rendition Disney Hindi; test only if it advertises >=720p and audio/identity checks confirm Disney Channel India, not Junior.",
        "expected_audio": "hi",
        "min_height": 720,
        "identity_sources": [
            "github.com/Sonuiptvnew/Sonuiptvnew/Sonuiptvskystream: Disney Hindi (2), exact Play.mv /1.m3u8 URL",
            "github.com/Sonuiptvnew/Sonuiptvnew/Sonuiptvfree: Disney Channel variants from same provider"
        ]
    },


    # 2026-12-03 fresh public-list discoveries (read-only; not user-failed URLs).
    # Sonic Hindi: Jio ID 815, independently named in public playlists.
    {
        "channel": "Sonic Hindi",
        "url": "http://hardcore-keldysh.64-227-150-121.plesk.page:80/getm3u8/815/master.m3u8",
        "evidence": "Fresh public JEO-IPTV-Playlist-By-Techedubyte M3U lists this exact endpoint as Sonic Hindi; compare Jio ID 815 with SM-IPTV public list.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/hmripon66/JEO-IPTV-Playlist-By-Techedubyte: exact URL labelled Sonic Hindi with official Jio logo",
            "github.com/sm-monirulislam/SM-IPTV: Jio ID 815 explicitly labelled Sonic Hindi"
        ],
        "source_network_note": "Resolve media host and segments; require globally routed non-BDIX origin."
    },
    # Sonic Bangla: public Jio 1345 relay (not the BDIX Balaji host).
    {
        "channel": "Sonic Bangla",
        "url": "https://sflex07.fun:443/07/jio/app/ts_live_1345.m3u8",
        "evidence": "Fresh public Jio playlist gist identifies ID 1345 as Sonic Bangla with official Jio logo; independently cross-check with published Jio 1345 listings.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/Dev-Gaminger010/jio.m3a: exact Jio ID 1345 Sonic Bangla endpoint and official logo",
            "github.com/niptv/tvtelugu.github.io/playlist/jio.html: exact Jio ID 1345 Sonic Bangla/Bengali mapping"
        ],
        "source_network_note": "Resolve media host and segments; require globally routed non-BDIX origin."
    },
    # Disney Channel India HD (not Disney Junior); public listing labels 1080p.
    {
        "channel": "Disney HD Hindi",
        "url": "http://103.250.28.74:8000/play/a01k/index.m3u8",
        "evidence": "Fresh public ZeiTeria playlist explicitly labels this exact feed Disney Channel (India) HD (1080p); independently verify station identity, Hindi speech and >=720p rendition.",
        "expected_audio": "hi",
        "min_height": 720,
        "identity_sources": [
            "github.com/ZeiTeria/68851fb02bbb95525d89ff0ff0afceae/playlist.m3u: exact URL labelled Disney Channel (India) HD (1080p)",
            "iptvshub.net/channels/stations/in/disneychannel: DisneyChannel.in HD feed identity and Hindi as an HD audio language"
        ],
        "source_network_note": "Resolve media host and segments; require globally routed non-BDIX origin."
    },

    # 2026-12-08 fresh public-list leads; read-only runner audit, no Main edits.
    {
        "channel": "Sonic Bangla",
        "url": "https://live.dinesh29.com.np/stream/jiotv/sonicbangla/master.m3u8",
        "evidence": "Fresh public CricZone/BDStreamHub M3U lists this exact endpoint as Sonic Bangla; cross-check Jio channel ID 1345 and Bengali language against independent public Jio catalogues.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/CricZone/BDStreamHub/index.html: exact URL labelled Sonic Bangla",
            "github.com/Developer-Kishor/livetv/channels.m3u: Jio ID 1345 Sonic Bangla, Bengali, official logo"
        ],
        "source_network_note": "Resolve and confirm globally routed non-BDIX origin before publication."
    },

]

def is_media_fragment(data):
    if direct_media_ok(data):
        return True
    # CMAF fMP4 chunks usually start with styp or moof boxes.
    if len(data) > 512 and any(data[4:8] == x for x in (b"moof", b"styp", b"ftyp", b"mdat")):
        return True
    return False

def normalise_language(value):
    value = str(value or "").strip().lower().replace("_", "-").split("-", 1)[0]
    return {
        "hin": "hi", "hindi": "hi",
        "ben": "bn", "beng": "bn", "bengali": "bn", "bangla": "bn",
    }.get(value, value)


def test(entry):
    result = {**entry, "manifest_ok": False, "media_segment_verified": False,
              "advertised_max_height": 0, "verified_video_height": 0,
              "advertised_audio_languages": [], "ffprobe_audio_languages": [],
              "decoded_video_height": 0, "video_decode_ok": False,
              "identity_evidence_count": len(set(entry.get("identity_sources", []))),
              "channel_identity_verified": False, "hindi_or_bangla_audio_verified": False,
              "link3_verified": bool(entry.get("user_verified_link3", False)),
              "audio_stream_present": False, "speech_language": None,
              "speech_language_probability": 0.0, "speech_text_chars": 0,
              "speech_language_verified": False, "language_evidence_conflict": False,
              "publish_eligible": False,
              "note": "GitHub runner-only test. Playlist is unchanged; this does not establish Link3 playback."}
    current = entry["url"]
    if entry.get("source_network_note"):
        host = urllib.parse.urlsplit(current).hostname
        try:
            result["resolved_ips"] = sorted({
                item[4][0] for item in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
            })
        except Exception as exc:
            result["dns_error"] = type(exc).__name__ + ": " + str(exc)[:140]
    if not allowed(current):
        result["error"] = "URL excluded by existing source-safety filter"
        return result
    try:
        languages = set()
        for _ in range(4):
            body, _ = fetch_hls_bytes(current, 24000, 9)
            manifest_host = urllib.parse.urlsplit(current).hostname
            if manifest_host:
                result.setdefault("manifest_hosts", [])
                if manifest_host not in result["manifest_hosts"]:
                    result["manifest_hosts"].append(manifest_host)
            text = body.decode("utf-8-sig", "replace")
            if "#EXTM3U" not in text[:500]:
                result["error"] = "No HLS manifest"
                return result
            if "METHOD=SAMPLE-AES" in text or "KEYFORMAT=" in text:
                result["error"] = "Protected/DRM stream is not supported"
                return result
            result["manifest_ok"] = True
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            for line in lines:
                if line.startswith("#EXT-X-MEDIA:") and "TYPE=AUDIO" in line:
                    m = re.search(r'LANGUAGE="([^"]+)"', line, re.I)
                    if m:
                        languages.add(normalise_language(m.group(1)))
            result["advertised_audio_languages"] = sorted(languages)
            result["hindi_or_bangla_audio_verified"] = entry["expected_audio"] in languages
            if "#EXT-X-STREAM-INF" in text:
                variants = []
                for i, line in enumerate(lines[:-1]):
                    if line.startswith("#EXT-X-STREAM-INF") and not lines[i+1].startswith("#"):
                        m = re.search(r'RESOLUTION=\d+x(\d+)', line, re.I)
                        height = int(m.group(1)) if m else 0
                        variants.append((height, urllib.parse.urljoin(current, lines[i+1])))
                if not variants:
                    result["error"] = "Master has no valid variant"
                    return result
                height, current = max(variants, key=lambda x: x[0])
                result["advertised_max_height"] = max(result["advertised_max_height"], height)
                continue
            if "#EXTINF" not in text:
                result["error"] = "No media-segment entries"
                return result
            fragments = [urllib.parse.urljoin(current, x) for x in lines if not x.startswith("#")]
            segment_hosts = sorted({
                urllib.parse.urlsplit(uri).hostname
                for uri in fragments
                if urllib.parse.urlsplit(uri).hostname
            })
            result["media_segment_hosts"] = segment_hosts
            result["media_segment_host_ips"] = {}
            for segment_host in segment_hosts:
                try:
                    result["media_segment_host_ips"][segment_host] = sorted({
                        item[4][0] for item in socket.getaddrinfo(segment_host, None, type=socket.SOCK_STREAM)
                    })
                except Exception as exc:
                    result["media_segment_host_ips"][segment_host] = ["DNS_ERROR: " + type(exc).__name__]
            for uri in reversed(fragments[-3:]):
                try:
                    fragment, ctype = fetch_hls_bytes(uri, 8192, 9)
                    if "text/html" in ctype or "application/json" in ctype:
                        continue
                    if is_media_fragment(fragment):
                        result["media_segment_verified"] = True
                        break
                except Exception:
                    pass
            result["hindi_or_bangla_audio_verified"] = entry["expected_audio"] in languages
            # Inspect codec and embedded language tags only after an actual HLS
            # fragment was fetched. Tags are evidence, NOT proof of spoken audio
            # or channel identity. Never publish automatically from ffprobe.
            if result["media_segment_verified"]:
                try:
                    headers = request_headers(entry["url"], 24000)
                    probe_host = (urllib.parse.urlsplit(entry["url"]).hostname or "").lower()
                    probe_timeout_us = 20000000 if probe_host.endswith("dinesh29.com.np") else 8000000
                    command = ["ffprobe", "-v", "error", "-rw_timeout", str(probe_timeout_us)]
                    if headers.get("User-Agent"):
                        command.extend(["-user_agent", headers["User-Agent"]])
                    extra_headers = {k: v for k, v in headers.items() if k.lower() != "user-agent"}
                    if extra_headers:
                        command.extend(["-headers", "".join(f"{k}: {v}\r\n" for k, v in extra_headers.items())])
                    command.extend([
                        "-probesize", "500000", "-analyzeduration", "2000000",
                        "-show_entries", "stream=codec_type,codec_name,width,height:stream_tags=language,title,service_name,handler_name",
                        "-of", "json", entry["url"],
                    ])
                    proc = subprocess.run(command, capture_output=True, text=True, timeout=24, check=False)
                    if proc.returncode == 0 and proc.stdout.strip():
                        details = json.loads(proc.stdout)
                        streams = details.get("streams", [])[:8]
                        result["ffprobe_streams"] = streams
                        audio_streams = [stream for stream in streams if stream.get("codec_type") == "audio"]
                        result["audio_stream_present"] = bool(audio_streams)
                        result["audio_stream_count"] = len(audio_streams)
                        audio_languages = {
                            normalise_language(stream.get("tags", {}).get("language"))
                            for stream in streams
                            if stream.get("codec_type") == "audio" and stream.get("tags", {}).get("language")
                        }
                        result["ffprobe_audio_languages"] = sorted(audio_languages)
                        result["hindi_or_bangla_audio_verified"] = (
                            entry["expected_audio"] in (languages | audio_languages)
                        )
                        heights = [
                            int(stream.get("height", 0))
                            for stream in streams
                            if stream.get("codec_type") == "video" and str(stream.get("height", "")).isdigit()
                        ]
                        result["decoded_video_height"] = max(heights, default=0)
                        result["verified_video_height"] = max(
                            result["advertised_max_height"], result["decoded_video_height"]
                        )
                    else:
                        result["ffprobe_error"] = (proc.stderr or "ffprobe returned no stream data")[:200]
                    # Decode one actual video frame; manifest and segment bytes alone
                    # do not prove that the media payload is decodable.
                    decode = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-rw_timeout", str(probe_timeout_us)]
                    if headers.get("User-Agent"):
                        decode.extend(["-user_agent", headers["User-Agent"]])
                    if extra_headers:
                        decode.extend(["-headers", "".join(f"{k}: {v}\r\n" for k, v in extra_headers.items())])
                    decode.extend(["-i", entry["url"], "-map", "0:v:0", "-frames:v", "1", "-f", "null", "-"])
                    decoded = subprocess.run(decode, capture_output=True, text=True, timeout=28, check=False)
                    result["video_decode_ok"] = decoded.returncode == 0
                    if not result["video_decode_ok"]:
                        result["video_decode_error"] = (decoded.stderr or "video frame decode failed")[-220:]
                except Exception as exc:
                    result["ffprobe_error"] = type(exc).__name__ + ": " + str(exc)[:160]
            identity_sources = list(dict.fromkeys(entry.get("identity_sources", [])))
            result["identity_evidence_sources"] = identity_sources
            result["identity_evidence_count"] = len(identity_sources)
            # Require two independent public source mappings plus matching
            # stream-language metadata. Labels alone never verify audio.
            result["channel_identity_verified"] = (
                result["identity_evidence_count"] >= 2
                and result["hindi_or_bangla_audio_verified"]
            )
            result["verified_video_height"] = max(
                result["advertised_max_height"], result["decoded_video_height"]
            )
            height_ok = (
                not entry.get("min_height")
                or result["verified_video_height"] >= entry["min_height"]
            )
            result["publish_eligible"] = bool(
                result["media_segment_verified"]
                and result["video_decode_ok"]
                and result["channel_identity_verified"]
                and result["hindi_or_bangla_audio_verified"]
                and height_ok
            )
            if entry.get("min_height") and not height_ok:
                result["note"] += " Disney HD >=720p requirement not verified."
            if not result["media_segment_verified"]:
                result["note"] += " No valid MPEG-TS/fMP4 fragment fetched."
            if result["publish_eligible"]:
                result["note"] += " Runner media, frame-decode, two-source identity and audio-language gates passed; Link3 playback is still unverified."
            return result
        result["error"] = "Nested HLS manifest depth exceeded"
    except Exception as exc:
        result["error"] = type(exc).__name__ + ": " + str(exc)[:140]
    return result

def verify_speech_language(row, model):
    """Detect spoken language from a short audio sample; store no transcript."""
    path = None
    try:
        headers = request_headers(row["url"], 24000)
        handle = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        path = handle.name
        handle.close()
        speech_host = (urllib.parse.urlsplit(row["url"]).hostname or "").lower()
        speech_timeout_us = 20000000 if speech_host.endswith("dinesh29.com.np") else 10000000
        command = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-rw_timeout", str(speech_timeout_us)]
        if headers.get("User-Agent"):
            command.extend(["-user_agent", headers["User-Agent"]])
        extra_headers = {k: v for k, v in headers.items() if k.lower() != "user-agent"}
        if extra_headers:
            command.extend(["-headers", "".join(f"{k}: {v}\r\n" for k, v in extra_headers.items())])
        command.extend([
            "-i", row["url"], "-map", "0:a:0", "-t", "25",
            "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", path,
        ])
        extracted = subprocess.run(command, capture_output=True, text=True, timeout=55, check=False)
        if extracted.returncode != 0:
            row["speech_error"] = (extracted.stderr or "audio extraction failed")[-240:]
            return
        segments, info = model.transcribe(path, beam_size=1, vad_filter=True)
        chars = 0
        for segment in segments:
            chars += len((segment.text or "").strip())
        language = str(getattr(info, "language", "") or "").lower()
        probability = float(getattr(info, "language_probability", 0.0) or 0.0)
        row["speech_language"] = language or None
        row["speech_language_probability"] = round(probability, 3)
        row["speech_text_chars"] = chars
        row["speech_language_verified"] = (
            language == row.get("expected_audio")
            and probability >= 0.72
            and chars >= 25
        )
        row["speech_model"] = "faster-whisper-base"
    except Exception as exc:
        row["speech_error"] = type(exc).__name__ + ": " + str(exc)[:180]
    finally:
        if path and os.path.exists(path):
            try:
                os.unlink(path)
            except OSError:
                pass


# Fresh 2026-12-09 public-list endpoints; append to the read-only audit pool.
CANDIDATES.extend([
    {
        "channel": "Sonic Hindi",
        "url": "https://jc.drmlive-01.workers.dev/815.m3u8",
        "evidence": "github.com/alopoki/trt21/api/playlist.php: tvg-id 815, tvg-language Hindi, Sonic logo; verify live identity/audio/media independently",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/alopoki/trt21/api/playlist.php: exact URL and Hindi language metadata for Sonic channel ID 815",
            "github.com/SArun61/IPTV/Jio.m3u: independent channel ID 815 mapping to Sonic Hindi",
            "iptv-org channel metadata for Sonic.in: India channel and Hindi language"
        ]
    },
    {
        "channel": "Sonic Bangla",
        "url": "https://bracnet.iptv.jadoodigital.com/live/sonic/playlist.m3u8",
        "evidence": "github.com/fahadskt/IPTV-Playlists/Old/Bangladesh IPTV: exact public endpoint labelled SONIC; uTvBD public channel listing identifies JadooDigital Sonic service as Nick Sonic Bangla",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/fahadskt/IPTV-Playlists/Old/Bangladesh IPTV: exact JadooDigital Sonic endpoint",
            "uTvBD public channel listing: JadooDigital Sonic endpoint identified as Nick Sonic Bangla",
            "github.com/sm-monirulislam/SM-IPTV/iptv_bd.m3u: independent Sonic Bangla identity and Bengali service mapping"
        ]
    },
    {
        "channel": "Sonic Bangla",
        "url": "https://bracnet.iptv.jadoodigital.com/live/sonic/chunks.m3u8",
        "evidence": "uTvBD public channel list explicitly labels the JadooDigital Sonic CDN endpoint Nick Sonic Bangla; independently inspect identity and Bengali audio",
        "expected_audio": "bn",
        "identity_sources": [
            "uTvBD public channel listing: exact CDN endpoint identified as Nick Sonic Bangla",
            "github.com/fahadskt/IPTV-Playlists/Old/Bangladesh IPTV: JadooDigital Sonic service",
            "github.com/sm-monirulislam/SM-IPTV/iptv_bd.m3u: independent Sonic Bangla identity and Bengali service mapping"
        ]
    },
])

def main():
    # Do not repeatedly probe URLs the user already reported as broken or
    # explicitly excluded. Deduplicate independent public-list mirrors too.
    catalog = json.loads(Path(__file__).with_name("channels.json").read_text(encoding="utf-8"))
    blocked = {
        channel["name"]: set(channel.get("user_reported_failures", []))
        | set(channel.get("exclude_urls", []))
        for channel in catalog
    }
    seen = set()
    to_probe = []
    skipped = 0
    for entry in CANDIDATES:
        key = (entry["channel"], entry["url"])
        if key in seen or entry["url"] in blocked.get(entry["channel"], set()):
            skipped += 1
            continue
        seen.add(key)
        to_probe.append(entry)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(test, to_probe))

    speech_rows = [
        row for row in results
        if row.get("media_segment_verified")
        and row.get("video_decode_ok")
        and row.get("audio_stream_present")
    ]
    speech_detector = "unavailable"
    if speech_rows:
        try:
            from faster_whisper import WhisperModel
            model = WhisperModel("base", device="cpu", compute_type="int8")
            speech_detector = "faster-whisper-base"
            for row in speech_rows:
                verify_speech_language(row, model)
        except Exception as exc:
            speech_detector = "unavailable: " + type(exc).__name__ + ": " + str(exc)[:160]

    publish_ready = 0
    for row in results:
        expected = row.get("expected_audio")
        metadata_languages = set(row.get("advertised_audio_languages", [])) | set(row.get("ffprobe_audio_languages", []))
        metadata_match = bool(expected and expected in metadata_languages)
        speech_match = bool(row.get("speech_language_verified"))
        row["hindi_or_bangla_audio_verified"] = metadata_match or speech_match
        row["metadata_language_mismatch"] = bool(
            metadata_languages and expected not in metadata_languages
        )
        # Strong spoken-language detection can override a mislabelled HLS tag.
        row["language_evidence_conflict"] = bool(
            row["metadata_language_mismatch"] and not speech_match
        )
        identity_sources = list(dict.fromkeys(row.get("identity_sources", [])))
        row["identity_evidence_sources"] = identity_sources
        row["identity_evidence_count"] = len(identity_sources)
        row["channel_identity_verified"] = (
            row["identity_evidence_count"] >= 2
            and row["hindi_or_bangla_audio_verified"]
        )
        height_ok = (
            not row.get("min_height")
            or row.get("verified_video_height", 0) >= row["min_height"]
        )
        row["network_verified_non_bdix"] = bool(row.get("network_verified_non_bdix", False))
        row["publish_eligible"] = bool(
            row.get("media_segment_verified")
            and row.get("video_decode_ok")
            and row.get("audio_stream_present")
            and row.get("channel_identity_verified")
            and row.get("hindi_or_bangla_audio_verified")
            and not row.get("language_evidence_conflict")
            and height_ok
            and row["network_verified_non_bdix"]
        )
        if row["publish_eligible"]:
            publish_ready += 1
        if row.get("language_evidence_conflict"):
            row["note"] += " Speech and stream language metadata conflict; manual review required."

    report = {
        "skipped_duplicate_or_user_failed": skipped,
        "checked_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "scope": "GitHub Actions network, NOT Link3. Source identity and audio-language evidence are not viewer confirmation.",
        "candidate_count": len(results),
        "verified_media_candidates": sum(bool(x["media_segment_verified"]) for x in results),
        "speech_checked_candidates": len(speech_rows),
        "speech_detector": speech_detector,
        "publish_eligible_candidates": publish_ready,
        "network_verified_non_bdix_candidates": sum(bool(x.get("network_verified_non_bdix")) for x in results),
        "publication_authorized": False,
        "candidates": results,
    }
    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("Three-channel candidate diagnostics complete:", report["verified_media_candidates"],
          "media candidates of", len(results), "(not published)")


# Fresh public GitHub playlist discoveries on 2026-12-09; read-only audit.
# The Jio API mirrors below are non-BDIX-oriented public relays, but their
# current network reachability and audio must be independently verified.
CANDIDATES.extend([
    {
        "channel": "Sonic Hindi",
        "url": "https://sports247.eu.org/api/app/live.php?id=815&e=.m3u8",
        "evidence": "2026-12-09 public GitHub Jio playlist explicitly maps ID 815 to Sonic Hindi; test live stream, spoken Hindi and media",
        "expected_audio": "hi",
        "source_network_note": "Public third-party Jio relay; resolve host/IP and assess non-BDIX reachability",
        "identity_sources": [
            "github.com/hmripon66/JEO-IPTV-Playlist-By-Techedubyte: Sonic Hindi Jio ID 815",
            "github.com/nepalicana/iptv/Jio FHD.m3u8: Sonic Hindi Jio ID 815",
            "github.com/bipuldey19/583ab22d8fc340e1e9e1ca8cf11659e9/jio.m3u: Jio 815 channel family mapping"
        ]
    },
    {
        "channel": "Sonic Bangla",
        "url": "https://sports247.eu.org/api/app/live.php?id=1345&e=.m3u8",
        "evidence": "2026-12-09 public GitHub Jio playlist explicitly maps ID 1345 to Sonic Bangla and Bengali language; verify live media and audio",
        "expected_audio": "bn",
        "source_network_note": "Public third-party Jio relay; resolve host/IP and assess non-BDIX reachability",
        "identity_sources": [
            "github.com/bipuldey19/583ab22d8fc340e1e9e1ca8cf11659e9/jio.m3u: Sonic Bangla ID 1345, Bengali",
            "github.com/Saniavijay/ec5ada120e37deaa85fefda040b4ab46/All indian channel link: Sonic Bangla ID 1345, Bengali",
            "github.com/sm-monirulislam/SM-IPTV/iptv_bd.m3u: Sonic Bangla ID 1345"
        ]
    },
    {
        "channel": "Disney HD Hindi",
        "url": "http://66.102.126.10:8000/play/a013/index.m3u8",
        "evidence": "2026-12-09 multiple independent public GitHub lists identify this exact endpoint as Disney Channel India HD (1080p), not Junior; Hindi audio and live media require verification",
        "expected_audio": "hi",
        "min_height": 720,
        "source_network_note": "Public endpoint from independent India-channel playlists; resolve host/IP and assess non-BDIX reachability",
        "identity_sources": [
            "github.com/Xenon-V/iptv/india_us.m3u8: DisneyChannel.in@HD, Disney Channel HD 1080p",
            "github.com/omkaarsavant/iptv/iptv.m3u: Disney Channel India HD 1080p",
            "github.com/Chandirasegaran/live-tv/channels.m3u: Disney Channel India HD, explicitly separate from Disney Junior"
        ]
    }
])


# Freshly discovered public-list candidates (2026-12-12); runner audit only.
# These are separate public endpoints and have not been user-reported as failed.
CANDIDATES.extend([
    {
        "channel": "Sonic Hindi",
        "url": "http://techmaxlive.ml/live.php?c=sonic_Hindi&q=1200&e=junk.m3u8",
        "evidence": "Public GitHub playlist rudrow/iptv (shima) explicitly labels this endpoint Sonic Hindi; independently corroborated as Jio ID 815 Hindi by arshdeep1112/Indian-IPTV; verify manifest, media and spoken Hindi.",
        "expected_audio": "hi",
        "identity_sources": [
            "github.com/rudrow/iptv/shima: Sonic Hindi endpoint label",
            "github.com/arshdeep1112/Indian-IPTV/channels/iptv_kids.m3u8: Sonic Hindi, Jio ID 815"
        ]
    },
    {
        "channel": "Sonic Bangla",
        "url": "https://bugsfreeweb.github.io/LiveTVCollector/BugsfreeStreams/StreamsTV-BD/sonic_bangla_242fda89.m3u8",
        "evidence": "Public GitHub LiveTVCollector StreamLinks-BD playlist labels the GitHub Pages HLS mirror Sonic Bangla; independently corroborated by joyesh24/ip.m3u and Shadmanislam/bdiptv playlist labels; verify actual feed and Bengali audio.",
        "expected_audio": "bn",
        "identity_sources": [
            "github.com/bugsfreeweb/LiveTVCollector/BugsfreeStreams/Output/StreamLinks-BD.m3u: Sonic Bangla label and GitHub Pages HLS URL",
            "github.com/joyesh24/ip.m3u: Sonic Bangla channel label",
            "github.com/Shadmanislam/bdiptv/BD IPTV.m3u: Nick Sonic Bangla label"
        ]
    }
])

# Newly found independent India-hosted Jio catalogue endpoints (2026-12-13).
# notes.io/euScX labels both channel IDs and languages; host metadata identifies
# 103.140.254.2 as SG Broadband Internet Pvt Ltd, India (not a Bangladesh BDIX range).
# Read-only candidate tests only; do not infer stream identity from playlist labels.
CANDIDATES.extend([
    {
        "channel": "Sonic Hindi",
        "url": "http://103.140.254.2:3500/live/815.m3u8",
        "evidence": "Public M3U at notes.io/euScX explicitly labels ID 815 Sonic Hindi and tvg-language Hindi; India-hosted SG Broadband endpoint; verify actual HLS media and spoken Hindi.",
        "expected_audio": "hi",
        "identity_sources": ["https://notes.io/euScX (Sonic Hindi, ID 815, language Hindi)", "https://streamtest.in/logs/http-103-140-254-2-3500-live-182-m3u8 (host provider/location: SG Broadband, India)"]
    },
    {
        "channel": "Sonic Bangla",
        "url": "http://103.140.254.2:3500/live/1345.m3u8",
        "evidence": "Public M3U at notes.io/euScX explicitly labels ID 1345 Sonic Bangla and tvg-language Bengali; India-hosted SG Broadband endpoint; verify actual HLS media and spoken Bengali.",
        "expected_audio": "bn",
        "identity_sources": ["https://notes.io/euScX (Sonic Bangla, ID 1345, language Bengali)", "https://streamtest.in/logs/http-103-140-254-2-3500-live-291-m3u8 (host provider/location: SG Broadband, India)"]
    }
])

if __name__ == "__main__":
    main()
