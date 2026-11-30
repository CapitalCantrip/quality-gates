struct S<'a> { t: &'a str }
fn f<'a>(s: &'a str) -> &'a str { s } // it's why
