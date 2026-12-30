//! Where the mixer's audio goes: the real device, or a null sink for tests and headless use.

use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Arc, Mutex};
use std::thread::JoinHandle;
use std::time::Duration;

use crossbeam_channel::Receiver;
use dap_audio_io::{AudioOutput, AudioSource, OutputDevice, StreamError};
use dap_mixer::{Mixer, MixerControl, mixer};

#[derive(Clone)]
pub enum OutputConfig {
    /// A sound device: the one chosen in the settings, else the system default.
    Device,
    /// No device: a thread pulls audio at `speed` × real time, optionally recording it.
    Null {
        sample_rate: u32,
        channels: usize,
        speed: f64,
        capture: Option<Arc<Mutex<Vec<f32>>>>,
        /// Breaks the running output on demand, as real devices do.
        faults: Option<Receiver<NullFault>>,
    },
}

/// Ways the null output can break.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum NullFault {
    /// The device disconnects and says so.
    Lost,
    /// The device silently stops asking for audio.
    Stall,
}

/// The mixer, counting rendered blocks so that a stalled device can be noticed.
struct MixerSource {
    mixer: Mixer,
    rendered: Arc<AtomicU64>,
}

impl AudioSource for MixerSource {
    fn render(&mut self, out: &mut [f32]) {
        self.mixer.render(out);
        self.rendered.fetch_add(1, Ordering::Relaxed);
    }
}

pub(crate) enum Output {
    Device(#[allow(dead_code)] AudioOutput),
    Null {
        stop: Arc<AtomicBool>,
        thread: Option<JoinHandle<()>>,
    },
}

impl Drop for Output {
    fn drop(&mut self) {
        if let Output::Null { stop, thread } = self {
            stop.store(true, Ordering::Relaxed);
            if let Some(t) = thread.take() {
                let _ = t.join();
            }
        }
    }
}

pub(crate) struct Started {
    pub output: Output,
    pub control: MixerControl,
    pub sample_rate: u32,
    pub channels: usize,
    /// Set once the device is gone and the output must be started again.
    pub lost: Arc<AtomicBool>,
    /// Grows with every block the device asks for, also while paused.
    pub rendered: Arc<AtomicU64>,
}

/// Names of the sound devices that can be chosen.
pub fn output_devices() -> Vec<String> {
    dap_audio_io::output_device_names()
}

/// Starts the output on `device` (by name; the default when `None` or not there). Must run
/// on the thread that keeps the result (cpal streams are not `Send`).
pub(crate) fn start(
    config: &OutputConfig,
    device: Option<&str>,
    mut on_error: impl FnMut(String) + Send + 'static,
) -> Result<Started, String> {
    let lost = Arc::new(AtomicBool::new(false));
    let rendered = Arc::new(AtomicU64::new(0));
    let lost_flag = lost.clone();
    // A lost device is recovered from, not reported.
    let mut on_error = move |e: StreamError| {
        if e.lost {
            lost_flag.store(true, Ordering::Relaxed);
        } else {
            on_error(e.message);
        }
    };
    match config {
        OutputConfig::Device => {
            let device = OutputDevice::named_or_default(device).map_err(|e| e.to_string())?;
            let (rate, ch) = (device.sample_rate(), device.channels());
            let (mixer, control) = mixer(rate, ch);
            let source = MixerSource {
                mixer,
                rendered: rendered.clone(),
            };
            let out = device
                .start(source, on_error)
                .map_err(|e| e.to_string())?;
            Ok(Started {
                output: Output::Device(out),
                control,
                sample_rate: rate,
                channels: ch,
                lost,
                rendered,
            })
        }
        OutputConfig::Null {
            sample_rate,
            channels,
            speed,
            capture,
            faults,
        } => {
            let (rate, ch) = (*sample_rate, *channels);
            let (mixer, control) = mixer(rate, ch);
            let mut source = MixerSource {
                mixer,
                rendered: rendered.clone(),
            };
            let stop = Arc::new(AtomicBool::new(false));
            let thread_stop = stop.clone();
            let capture = capture.clone();
            let faults = faults.clone();
            let block_frames = 480usize;
            let pause =
                Duration::from_secs_f64(block_frames as f64 / f64::from(rate) / speed.max(0.01));
            let thread = std::thread::Builder::new()
                .name("null-output".into())
                .spawn(move || {
                    let mut buf = vec![0.0f32; block_frames * ch];
                    while !thread_stop.load(Ordering::Relaxed) {
                        match faults.as_ref().and_then(|f| f.try_recv().ok()) {
                            Some(NullFault::Lost) => {
                                on_error(StreamError {
                                    message: "disconnected".into(),
                                    lost: true,
                                });
                                break;
                            }
                            Some(NullFault::Stall) => break,
                            None => {}
                        }
                        source.render(&mut buf);
                        if let Some(c) = &capture {
                            c.lock().expect("capture lock").extend_from_slice(&buf);
                        }
                        std::thread::sleep(pause);
                    }
                })
                .map_err(|e| e.to_string())?;
            Ok(Started {
                output: Output::Null {
                    stop,
                    thread: Some(thread),
                },
                control,
                sample_rate: rate,
                channels: ch,
                lost,
                rendered,
            })
        }
    }
}
