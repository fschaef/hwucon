// SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
//______________________________________________________________________________
//
// PURPOSE: FROM THE FEATURES OF 'Cargo.toml' TO THE SWITCHES OF THE PARSER
//          (README H-103). A feature takes something IN, as cargo wants it --
//          of two crates that ask for different ones both are served --, a
//          switch of 'src/hwucon.rs' leaves something OUT, so that a plain
//          'rustc src/hwucon.rs' builds the whole reader.
//
// It prints a line 'cargo:rustc-cfg=hwucon_without_<form>' per form that no
// feature names, and the widths of the numbers: the widest that is asked for.
//______________________________________________________________________________

const FORM: [&str; 13] = ["variants", "tables", "strings", "templates", "expressions", "joins", "long_texts", "roman", "utf16",
                          "positions", "fault_texts", "stream", "repr"];

/// RETURN: bool, the feature 'name' of 'Cargo.toml' is asked for.
fn feature_f(name: &str) -> bool { std::env::var_os(format!("CARGO_FEATURE_{}", name.to_uppercase())).is_some() }

/// RETURN: nothing; the parser is compiled with '--cfg <switch>'.
fn switch(name: &str) { println!("cargo:rustc-cfg={}", name); }

fn main() {
    println!("cargo:rerun-if-changed=build.rs");
    println!("cargo:rustc-check-cfg=cfg(hwucon_without_floats)");
    println!("cargo:rustc-check-cfg=cfg(hwucon_int_bits, values(\"8\", \"16\", \"32\", \"64\"))");
    println!("cargo:rustc-check-cfg=cfg(hwucon_float_bits, values(\"32\", \"64\"))");
    for form in FORM {
        println!("cargo:rustc-check-cfg=cfg(hwucon_without_{})", form);
        if !feature_f(form) { switch(&format!("hwucon_without_{}", form)); }
    }
    println!("cargo:rustc-check-cfg=cfg(hwucon_static_memory)");
    if feature_f("static_memory") { switch("hwucon_static_memory"); }
    match ["64", "32", "16", "8"].iter().find(|bits| feature_f(&format!("int{}", bits))) {
        Some(bits) => switch(&format!("hwucon_int_bits=\"{}\"", bits)),
        None       => panic!("hwucon without its default features: name the width of an integer, one of 'int8', 'int16', 'int32', 'int64'"),
    }
    match ["64", "32"].iter().find(|bits| feature_f(&format!("float{}", bits))) {
        Some(bits) => switch(&format!("hwucon_float_bits=\"{}\"", bits)),
        None       => switch("hwucon_without_floats"),
    }
}
