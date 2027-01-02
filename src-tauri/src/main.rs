#![cfg_attr(
    all(not(debug_assertions), target_os = "windows"),
    windows_subsystem = "windows"
)]

#[cfg(target_os = "windows")]
use std::os::windows::process::CommandExt;

use std::{
    io::{BufRead, BufReader, Write},
    path::PathBuf,
    process::{Child, Command, Stdio},
    sync::{
        atomic::{AtomicU16, Ordering},
        Arc, Mutex,
    },
    time::{Duration, Instant},
};
use tauri::{
    menu::{Menu, MenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    webview::NewWindowResponse,
    AppHandle, Manager, WebviewUrl, WebviewWindowBuilder, WindowEvent,
};

type Service = Arc<Mutex<Option<Child>>>;

#[cfg(target_os = "windows")]
fn profile() -> PathBuf {
    PathBuf::from(std::env::var_os("LOCALAPPDATA").expect("LOCALAPPDATA"))
        .join("OpportunityRadarBeta")
}

#[cfg(target_os = "macos")]
fn profile() -> PathBuf {
    if let Some(custom) = std::env::var_os("OR_MACOS_APP_SUPPORT") {
        return PathBuf::from(custom).join("OpportunityRadarBeta");
    }
    PathBuf::from(std::env::var_os("HOME").expect("HOME"))
        .join("Library")
        .join("Application Support")
        .join("OpportunityRadarBeta")
}

#[cfg(not(any(target_os = "windows", target_os = "macos")))]
fn profile() -> PathBuf {
    if let Some(xdg) = std::env::var_os("XDG_DATA_HOME") {
        return PathBuf::from(xdg).join("OpportunityRadarBeta");
    }
    PathBuf::from(std::env::var_os("HOME").expect("HOME"))
        .join(".local")
        .join("share")
        .join("OpportunityRadarBeta")
}

fn sidecar_filename() -> &'static str {
    #[cfg(target_os = "windows")]
    {
        "RadarService.exe"
    }
    #[cfg(not(target_os = "windows"))]
    {
        "RadarService"
    }
}

fn show(app: &AppHandle) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.show();
        let _ = window.unminimize();
        let _ = window.set_focus();
    }
}

fn send(service: &Service, command: &str) {
    if let Some(pipe) = service
        .lock()
        .unwrap()
        .as_mut()
        .and_then(|child| child.stdin.as_mut())
    {
        let _ = writeln!(pipe, "{command}");
    }
}

fn stop(service: &Service) {
    let mut owned = service.lock().unwrap().take();
    if let Some(child) = owned.as_mut() {
        drop(child.stdin.take());
        let end = Instant::now() + Duration::from_secs(20);
        while matches!(child.try_wait(), Ok(None)) && Instant::now() < end {
            std::thread::sleep(Duration::from_millis(100));
        }
        if matches!(child.try_wait(), Ok(None)) {
            let _ = child.kill();
        }
        let _ = child.wait();
    }
}

fn external(url: &tauri::Url) {
    if matches!(url.scheme(), "https" | "http") && url.host_str() != Some("127.0.0.1") {
        let _ = open::that_detached(url.as_str());
    }
}

fn spawn_sidecar() -> Result<Child, Box<dyn std::error::Error>> {
    let exe = std::env::current_exe()?.with_file_name(sidecar_filename());
    let mut cmd = Command::new(exe);
    cmd.arg("--sidecar")
        .stdin(Stdio::piped())
        .stdout(Stdio::piped())
        .stderr(Stdio::null());
    #[cfg(target_os = "windows")]
    {
        cmd.creation_flags(0x08000000);
    }
    Ok(cmd.spawn()?)
}

fn launch(
    app: AppHandle,
    service: Service,
    port: Arc<AtomicU16>,
) -> Result<(), Box<dyn std::error::Error>> {
    let mut child = spawn_sidecar()?;
    let stdout = child.stdout.take().unwrap();
    *service.lock().unwrap() = Some(child);
    let (tx, rx) = std::sync::mpsc::channel();
    std::thread::spawn(move || {
        for line in BufReader::new(stdout).lines().map_while(Result::ok) {
            if let Some(text) = line.strip_prefix("RADAR ") {
                let _ = tx.send(text.to_owned());
            }
        }
    });
    let address = rx.recv_timeout(Duration::from_secs(60))?;
    let url = tauri::Url::parse(&address)?;
    if url.scheme() != "http" || url.host_str() != Some("127.0.0.1") {
        return Err("Invalid address".into());
    }
    port.store(url.port().ok_or("missing port")?, Ordering::Release);
    let window = app.get_webview_window("main").ok_or("window closed")?;
    window.navigate(url)?;
    loop {
        std::thread::sleep(Duration::from_millis(700));
        let Some(status) = service.lock().unwrap().as_mut().map(|p| p.try_wait()) else {
            return Ok(());
        };
        if let Some(code) = status? {
            if code.success() {
                app.exit(0);
                return Ok(());
            }
            return Err("Service ended".into());
        }
    }
}

fn main() {
    let service: Service = Default::default();
    let run = service.clone();
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|app, _, _| show(app)))
        .setup(move |app| {
            let port = Arc::new(AtomicU16::new(0));
            let allowed = port.clone();
            let builder =
                WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                    .title(concat!("机会雷达 Beta · ", env!("CARGO_PKG_VERSION")))
                    .inner_size(1240., 840.)
                    .min_inner_size(540., 540.)
                    .center()
                    .on_navigation(move |url| {
                        let own = url.scheme() == "http"
                            && url.host_str() == Some("127.0.0.1")
                            && url.port() == Some(allowed.load(Ordering::Acquire));
                        if own
                            || url.host_str() == Some("tauri.localhost")
                            || url.scheme() == "tauri"
                        {
                            return true;
                        }
                        external(url);
                        false
                    })
                    .on_new_window(|url, _| {
                        external(&url);
                        NewWindowResponse::Deny
                    });
            #[cfg(target_os = "windows")]
            let builder = builder.data_directory(profile().join("webview"));
            let window = builder.build()?;
            let shell = window.clone();
            window.on_window_event(move |event| {
                if let WindowEvent::CloseRequested { api, .. } = event {
                    if !profile().join("close-exits").exists() {
                        api.prevent_close();
                        let _ = shell.hide();
                    }
                }
            });
            let item = |id: &str, name: &str| MenuItem::with_id(app, id, name, true, None::<&str>);
            let reopen = item("open", "打开机会雷达")?;
            let sync = item("sync", "立即同步")?;
            let paused = profile().join("paused");
            let pause = item(
                "pause",
                if paused.exists() {
                    "恢复采集"
                } else {
                    "暂停采集"
                },
            )?;
            let updates = item("updates", "版本与更新…")?;
            let logs = item("logs", "查看日志")?;
            let quit = item("exit", "退出机会雷达")?;
            let menu = Menu::with_items(app, &[&reopen, &sync, &pause, &updates, &logs, &quit])?;
            let commands = run.clone();
            let mut tray_builder = TrayIconBuilder::new()
                .tooltip("机会雷达 Beta")
                .menu(&menu)
                .show_menu_on_left_click(false)
                .on_menu_event(move |app, event| match event.id().as_ref() {
                    "open" => show(app),
                    "exit" => app.exit(0),
                    "sync" => send(&commands, "sync"),
                    "logs" => {
                        let _ = open::that_detached(profile().join("data/logs"));
                    }
                    "updates" => {
                        show(app);
                        if let Some(w) = app.get_webview_window("main") {
                            let _ = w.eval("window.dispatchEvent(new Event('or-about'))");
                        }
                    }
                    "pause" => {
                        if paused.exists() {
                            let _ = std::fs::remove_file(&paused);
                        } else {
                            let _ = std::fs::create_dir_all(profile());
                            let _ = std::fs::write(&paused, b"1");
                        }
                        let _ = pause.set_text(if paused.exists() {
                            "恢复采集"
                        } else {
                            "暂停采集"
                        });
                    }
                    _ => (),
                })
                .on_tray_icon_event(|tray, event| {
                    if let TrayIconEvent::Click {
                        button: MouseButton::Left,
                        button_state: MouseButtonState::Up,
                        ..
                    } = event
                    {
                        show(tray.app_handle())
                    }
                });
            if let Some(icon) = app.default_window_icon() {
                tray_builder = tray_builder.icon(icon.clone());
            }
            tray_builder.build(app)?;
            let handle = app.handle().clone();
            std::thread::spawn(move || {
                if launch(handle.clone(), run.clone(), port).is_err() {
                    stop(&run);
                    if let Some(w) = handle.get_webview_window("main") {
                        #[cfg(target_os = "windows")]
                        let err_url = "http://tauri.localhost/index.html#error";
                        #[cfg(not(target_os = "windows"))]
                        let err_url = "tauri://localhost/index.html#error";
                        let _ = w.navigate(tauri::Url::parse(err_url).unwrap());
                        show(&handle);
                    }
                }
            });
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("无法启动机会雷达");
    app.run(move |app_handle, event| {
        let _ = &app_handle;
        match event {
            #[cfg(target_os = "macos")]
            tauri::RunEvent::Reopen { .. } => show(app_handle),
            tauri::RunEvent::Exit => stop(&service),
            _ => (),
        }
    });
}
