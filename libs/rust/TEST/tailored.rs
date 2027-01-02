// SPDX-License: MIT; Project HWUCON; (C) Frank-Rene Schaefer
//______________________________________________________________________________
//
// PURPOSE: ONE BUILD OF THE PARSER, for 'test-tailored.rs': the Makefile
//          compiles the parser and this file once per set of features. Needs
//          no part that a feature brings in.
//______________________________________________________________________________
use hwucon::{Node, ObjectNode, Value};

/// What a build reads of a text: the tree, the faults -- a line each --, and
/// whether there is one.
pub struct Tailored { pub tree: String, pub fault: String, pub fault_f: bool }

/// RETURN: String, 'x' as C's '%.6g' writes it.
#[cfg(not(hwucon_without_floats))]
fn six_digits(x: f64) -> String {
    let text = format!("{:.5e}", x);
    let (mantissa, exponent) = text.split_once('e').unwrap();
    let exponent: i32 = exponent.parse().unwrap();
    if (-4..6).contains(&exponent) {
        let text = format!("{:.*}", (5 - exponent) as usize, x);
        return if text.contains('.') { text.trim_end_matches('0').trim_end_matches('.').to_string() } else { text };
    }
    format!("{}e{}{:02}", mantissa.trim_end_matches('0').trim_end_matches('.'), if exponent < 0 { '-' } else { '+' }, exponent.abs())
}

fn say_object(out: &mut String, object: &ObjectNode) {
    out.push_str("{ ");
    for entry in &object.entry_list { out.push_str(&entry.key); out.push_str(": "); say_node(out, &entry.node); out.push(' '); }
    out.push('}');
}

/// RETURN: nothing; the values below 'node', no places: '{ a: 1, b: [ "x" ] }'.
fn say_node(out: &mut String, node: &Node) {
    match node {
        Node::Object(object) => say_object(out, object),
        Node::List(list) => {
            out.push_str("[ ");
            for item in &list.item_list { say_node(out, item); out.push(' '); }
            out.push(']');
        }
        Node::Scalar(scalar) => out.push_str(&match &scalar.value {
            Value::Null     => "null".to_string(),
            Value::Bool(b)  => b.to_string(),
            Value::Int(n)   => n.to_string(),
            #[cfg(not(hwucon_without_floats))]
            #[allow(clippy::unnecessary_cast)]                 // 'Float' is 'f32' in some builds
            Value::Float(x) => format!("{}f", six_digits(*x as f64)),
            #[cfg(not(hwucon_without_strings))]
            Value::Str(s)   => format!("\"{}\"", s),
        }),
    }
}

/// RETURN: Tailored, what this build reads of 'text'.
pub fn read(text: &[u8]) -> Tailored {
    let (document, fault_list) = hwucon::parse(text, "text", None);
    let (mut tree, mut fault) = (String::new(), String::new());
    say_object(&mut tree, &document);
    for it in &fault_list {
        fault.push_str(&format!("{} {}{}{}\n", it.position, it.kind.name(), if it.message.is_empty() { "" } else { ": " }, it.message));
    }
    Tailored { tree, fault, fault_f: !fault_list.is_empty() }
}

/// RETURN: nothing; the text is read, and what was read given back.
pub fn read_alone(text: &[u8]) { drop(hwucon::parse(text, "text", None)); }
