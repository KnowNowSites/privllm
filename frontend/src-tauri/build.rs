fn main() {
    // Explicitly embed the app.manifest so Windows forces UAC elevation
    let windows = tauri_build::WindowsAttributes::new()
        .app_manifest(include_str!("app.manifest"));

    tauri_build::try_build(
        tauri_build::Attributes::new().windows_attributes(windows),
    )
    .expect("failed to run build script");
}