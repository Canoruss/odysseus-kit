use std::{
    collections::{hash_map::RandomState, HashMap},
    hash::BuildHasher,
    io::ErrorKind,
    path::{Path, PathBuf},
};

#[derive(Default)]
pub struct Downloads {
    keys: RandomState,
    active: HashMap<u64, (usize, Vec<PathBuf>)>,
}

impl Downloads {
    pub fn reserve(&mut self, url: &str, dir: &Path, suggested: &Path) -> Option<PathBuf> {
        let name = suggested.file_name()?;
        if !dir.is_absolute() {
            return None;
        }
        std::fs::create_dir_all(dir).ok()?;
        let base = Path::new(name);
        let mut path = dir.join(candidate(base, 0)?);
        for n in 1..=10_000 {
            let busy = self
                .active
                .values()
                .any(|(_, paths)| paths.iter().any(|p| same(p, &path)));
            if !busy {
                match path.symlink_metadata() {
                    Err(e) if e.kind() == ErrorKind::NotFound => {
                        let group = self.active.entry(self.keys.hash_one(url)).or_default();
                        group.0 += 1;
                        group.1.push(path.clone());
                        return Some(path);
                    }
                    Err(_) => return None,
                    Ok(_) => {}
                }
            }
            path = dir.join(candidate(base, n)?);
        }
        None
    }

    // Failed downloads may have no path. Keep reservations until all requests
    // for the same URL finish, without retaining URLs containing private data.
    pub fn finish(&mut self, url: &str) {
        let key = self.keys.hash_one(url);
        if let Some(group) = self.active.get_mut(&key) {
            group.0 -= 1;
            if group.0 == 0 {
                self.active.remove(&key);
            }
        }
    }
}

// NTFS counts UTF-16 code units per component, including the collision suffix.
#[cfg(any(windows, test))]
fn windows_stem<'a>(stem: &'a str, suffix: &str) -> Option<&'a str> {
    let mut left = 255usize.checked_sub(suffix.encode_utf16().count())?;
    for (pos, ch) in stem.char_indices() {
        if ch.len_utf16() > left {
            let prefix = stem[..pos].trim_end_matches([' ', '.']);
            return (!prefix.is_empty()).then_some(prefix);
        }
        left -= ch.len_utf16();
    }
    Some(stem)
}

fn candidate(base: &Path, index: usize) -> Option<std::ffi::OsString> {
    let mut suffix = std::ffi::OsString::new();
    if index != 0 {
        suffix.push(format!(" ({index})"));
    }
    if let Some(ext) = base.extension() {
        suffix.push(".");
        suffix.push(ext);
    }
    let stem = base.file_stem()?;
    // Linux NAME_MAX counts bytes. Keep the extension and the entire counter.
    #[cfg(target_os = "linux")]
    let stem = {
        let limit = 255usize.checked_sub(suffix.len())?;
        if stem.len() > limit {
            let text = stem.to_str()?;
            let mut end = limit;
            while !text.is_char_boundary(end) {
                end -= 1;
            }
            if end == 0 {
                return None;
            }
            std::ffi::OsStr::new(&text[..end])
        } else {
            stem
        }
    };
    #[cfg(windows)]
    let stem = std::ffi::OsStr::new(windows_stem(stem.to_str()?, suffix.to_str()?)?);
    let mut name = stem.to_owned();
    name.push(suffix);
    if name == "." || name == ".." {
        return None;
    }
    Some(name)
}

fn same(a: &Path, b: &Path) -> bool {
    #[cfg(windows)]
    {
        a.to_string_lossy().to_lowercase() == b.to_string_lossy().to_lowercase()
    }
    #[cfg(not(windows))]
    {
        a == b
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    fn check(f: impl FnOnce(&mut Downloads, &Path)) {
        let p = std::env::temp_dir().join(format!(
            "ody-{}-{}",
            std::process::id(),
            std::thread::current().name().unwrap().replace(':', "_")
        ));
        std::fs::create_dir(&p).unwrap();
        f(&mut Downloads::default(), &p);
        std::fs::remove_dir_all(p).unwrap();
    }
    #[test]
    fn duplicate() {
        check(|d, p| {
            std::fs::write(p.join("x.pdf"), b"first").unwrap();
            assert_eq!(
                d.reserve("a", p, Path::new("x.pdf")),
                Some(p.join("x (1).pdf"))
            );
            assert_eq!(std::fs::read(p.join("x.pdf")).unwrap(), b"first");
        })
    }
    #[test]
    fn unavailable() {
        check(|d, p| {
            std::fs::write(p.join("file"), b"").unwrap();
            assert!(d.reserve("a", &p.join("file"), Path::new("x")).is_none());
        })
    }
    #[test]
    fn invalid() {
        check(|d, p| {
            assert!(d.reserve("a", p, Path::new("")).is_none());
            assert!(d
                .reserve("a", Path::new("relative"), Path::new("x"))
                .is_none());
        })
    }
    #[test]
    fn basename() {
        check(|d, p| {
            assert_eq!(
                d.reserve("a", p, Path::new("../pasta/ação.txt")),
                Some(p.join("ação.txt"))
            );
        })
    }
    #[test]
    fn parallel_requests() {
        check(|d, p| {
            let x = Path::new("x");
            assert_eq!(d.reserve("a", p, x), Some(p.join(x)));
            assert_eq!(d.reserve("b", p, x), Some(p.join("x (1)")));
            d.finish("a");
            assert_eq!(d.reserve("c", p, x), Some(p.join(x)));
        })
    }
    #[test]
    fn failure_without_path() {
        check(|d, p| {
            let x = Path::new("x");
            d.reserve("a", p, x).unwrap();
            d.reserve("a", p, x).unwrap();
            d.finish("a");
            assert_eq!(d.reserve("b", p, x), Some(p.join("x (2)")));
            d.finish("a");
            assert_eq!(d.reserve("a", p, x), Some(p.join(x)));
        })
    }
    #[cfg(unix)]
    #[test]
    fn broken_link() {
        check(|d, p| {
            std::os::unix::fs::symlink(p.join("missing"), p.join("x")).unwrap();
            assert_eq!(d.reserve("a", p, Path::new("x")), Some(p.join("x (1)")));
        })
    }

    #[test]
    fn exhausted() {
        check(|d, p| {
            std::fs::write(p.join("x"), b"first").unwrap();
            for i in 1..10000 {
                std::fs::hard_link(p.join("x"), p.join(format!("x ({i})"))).unwrap();
            }
            assert_eq!(d.reserve("a", p, Path::new("x")), None);
        })
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn long_duplicate() {
        check(|d, p| {
            let name = format!("{}a.pdf", "ç".repeat(125));
            std::fs::write(p.join(&name), b"first").unwrap();
            let next = d.reserve("a", p, Path::new(&name)).unwrap();
            assert!(next.to_str().unwrap().ends_with(" (1).pdf"));
            std::fs::File::create_new(next).unwrap();
            assert_eq!(std::fs::read(p.join(name)).unwrap(), b"first");
        })
    }

    #[cfg(target_os = "linux")]
    #[test]
    fn oversized_unicode() {
        check(|d, p| {
            let name = format!("{}.txt", "📚".repeat(100));
            let first = d.reserve("a", p, Path::new(&name)).unwrap();
            let second = d.reserve("b", p, Path::new(&name)).unwrap();
            for path in [first, second] {
                assert!(path.to_str().unwrap().ends_with(".txt"));
                std::fs::File::create_new(path).unwrap();
            }
        })
    }

    #[test]
    fn windows_duplicate() {
        let stem = "ç".repeat(251);
        assert_eq!(windows_stem(&stem, ".pdf"), Some(stem.as_str()));
        assert_eq!(windows_stem(&stem, " (1).pdf").unwrap(), "ç".repeat(247));
    }
    #[test]
    fn windows_surrogate_pair() {
        assert_eq!(
            windows_stem(&"📚".repeat(150), ".txt").unwrap(),
            "📚".repeat(125)
        );
    }
    #[test]
    fn windows_extension() {
        assert_eq!(
            windows_stem(&"a".repeat(255), " (99).📚").unwrap().len(),
            247
        );
    }
    #[test]
    fn windows_no_space() {
        assert_eq!(windows_stem("a", &"x".repeat(256)), None);
        assert_eq!(windows_stem("📚", &"x".repeat(254)), None);
    }

    #[cfg(windows)]
    #[test]
    fn windows_parallel_long_names() {
        check(|d, p| {
            let name = format!("{}.pdf", "a".repeat(251));
            assert_eq!(d.reserve("a", p, Path::new(&name)), Some(p.join(&name)));
            let expected = format!("{} (1).pdf", "a".repeat(247));
            assert_eq!(d.reserve("b", p, Path::new(&name)), Some(p.join(expected)));
        });
    }
}
