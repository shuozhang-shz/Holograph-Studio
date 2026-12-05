//! Cross-platform process-tree guardian ensuring that the Python sidecar AND any child
//! processes it spawns (xelatex, kpsewhich, pandoc, profiling workers) are cleanly terminated
//! on shutdown or even if the Tauri desktop app crashes unexpectedly.

use std::process::{Child, Command};

#[cfg(windows)]
pub const CREATE_NO_WINDOW: u32 = 0x0800_0000;

#[cfg(windows)]
mod platform {
    use super::*;
    use std::ffi::c_void;
    use std::mem::size_of;
    use std::os::windows::io::AsRawHandle;
    use std::os::windows::process::CommandExt;
    use std::ptr;
    use windows_sys::Win32::Foundation::{CloseHandle, HANDLE};
    use windows_sys::Win32::System::JobObjects::{
        AssignProcessToJobObject, CreateJobObjectW, JobObjectExtendedLimitInformation,
        SetInformationJobObject, TerminateJobObject, JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
    };

    pub struct ProcessGuard {
        job: HANDLE,
    }

    // Kernel Job Object HANDLE is safe to send/share across threads.
    unsafe impl Send for ProcessGuard {}
    unsafe impl Sync for ProcessGuard {}

    impl ProcessGuard {
        pub fn new() -> Result<Self, String> {
            unsafe {
                let job = CreateJobObjectW(ptr::null(), ptr::null());
                if job.is_null() {
                    return Err("CreateJobObjectW failed".to_string());
                }
                let mut info: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = std::mem::zeroed();
                info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE;
                let ok = SetInformationJobObject(
                    job,
                    JobObjectExtendedLimitInformation,
                    &info as *const _ as *const c_void,
                    size_of::<JOBOBJECT_EXTENDED_LIMIT_INFORMATION>() as u32,
                );
                if ok == 0 {
                    CloseHandle(job);
                    return Err("SetInformationJobObject(KILL_ON_JOB_CLOSE) failed".to_string());
                }
                Ok(Self { job })
            }
        }

        pub fn configure_command(cmd: &mut Command) {
            cmd.creation_flags(CREATE_NO_WINDOW);
        }

        pub fn assign(&self, child: &Child) -> Result<(), String> {
            unsafe {
                let handle = child.as_raw_handle() as HANDLE;
                let ok = AssignProcessToJobObject(self.job, handle);
                if ok == 0 {
                    return Err("AssignProcessToJobObject failed".to_string());
                }
                Ok(())
            }
        }

        pub fn terminate(&self) {
            unsafe {
                if !self.job.is_null() {
                    let _ = TerminateJobObject(self.job, 1);
                }
            }
        }
    }

    impl Drop for ProcessGuard {
        fn drop(&mut self) {
            unsafe {
                if !self.job.is_null() {
                    let _ = CloseHandle(self.job);
                    self.job = ptr::null_mut();
                }
            }
        }
    }
}

#[cfg(unix)]
mod platform {
    use super::*;
    use std::os::unix::process::CommandExt;
    use std::sync::Mutex;

    pub struct ProcessGuard {
        pgid: Mutex<Option<i32>>,
    }

    impl ProcessGuard {
        pub fn new() -> Result<Self, String> {
            Ok(Self {
                pgid: Mutex::new(None),
            })
        }

        pub fn configure_command(cmd: &mut Command) {
            // Place sidecar into its own process group so shutdown kills xelatex/pandoc children too.
            unsafe {
                cmd.pre_exec(|| {
                    libc::setpgid(0, 0);
                    Ok(())
                });
            }
        }

        pub fn assign(&self, child: &Child) -> Result<(), String> {
            if let Ok(mut slot) = self.pgid.lock() {
                *slot = Some(child.id() as i32);
            }
            Ok(())
        }

        pub fn terminate(&self) {
            if let Ok(mut slot) = self.pgid.lock() {
                if let Some(pgid) = slot.take() {
                    unsafe {
                        libc::killpg(pgid, libc::SIGTERM);
                    }
                    std::thread::sleep(std::time::Duration::from_millis(250));
                    unsafe {
                        libc::killpg(pgid, libc::SIGKILL);
                    }
                }
            }
        }
    }

    impl Drop for ProcessGuard {
        fn drop(&mut self) {
            self.terminate();
        }
    }
}

pub use platform::ProcessGuard;
