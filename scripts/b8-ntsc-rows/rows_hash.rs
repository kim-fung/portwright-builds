// Prints a hash of the effect's output for many settings and picture sizes. The last bit of every value counts.
use ntsc_rs::{
    NtscEffect,
    ctx::Context,
    settings::standard::{ChromaDemodulationFilter, ChromaLowpass, FilterType, LumaLowpass, UseField, VHSTapeSpeed},
    yiq_fielding::{BlitInfo, DeinterlaceMode, Rgb, YiqView, pixel_bytes_for},
};

fn add(hash: &mut u64, bytes: &[u8]) {
    for b in bytes {
        *hash = (*hash ^ *b as u64).wrapping_mul(0x100000001b3);
    }
}

fn main() {
    let full = image::load_from_memory(include_bytes!("../benches/balloons.png")).unwrap().to_rgb8();
    let ctx = Context::new();
    let mut effects = vec![("default", NtscEffect::default())];
    let mut e = NtscEffect::default();
    e.filter_type = FilterType::ConstantK;
    e.chroma_lowpass_in = ChromaLowpass::Light;
    e.chroma_lowpass_out = ChromaLowpass::Light;
    e.use_field = UseField::Both;
    e.composite_sharpening = -0.5;
    e.vhs_settings.settings.tape_speed = VHSTapeSpeed::SP;
    effects.push(("constant-k", e));
    let mut e = NtscEffect::default();
    e.input_luma_filter = LumaLowpass::None;
    e.chroma_demodulation = ChromaDemodulationFilter::TwoLineComb;
    e.use_field = UseField::Alternating;
    e.vhs_settings.settings.tape_speed = VHSTapeSpeed::EP;
    effects.push(("comb-ep", e));
    let mut e = NtscEffect::default();
    e.vhs_settings.enabled = false;
    e.ringing.enabled = false;
    effects.push(("no-vhs", e));

    let mut total = 0xcbf29ce484222325u64;
    for (name, effect) in &effects {
        for (w, h) in [(640u32, 480u32), (640, 478), (639, 377), (101, 37), (64, 15), (3, 9)] {
            let data = image::imageops::crop_imm(&full, 7.min(640 - w), 1.min(480 - h), w, h).to_image().into_raw();
            let (w, h) = (w as usize, h as usize);
            let mut hash = 0xcbf29ce484222325u64;
            for frame in [0, 1, 7] {
                let field = effect.use_field.to_yiq_field(frame);
                let mut buf = vec![0f32; YiqView::buf_length_for((w, h), field)];
                let mut yiq = YiqView::from_parts(&mut buf, (w, h), field);
                let blit = BlitInfo::from_full_frame(w, h, w * pixel_bytes_for::<Rgb, u8>());
                yiq.set_from_strided_buffer::<Rgb, u8, _>(&ctx, &data, blit, ());
                effect.apply_effect_to_yiq(&ctx, &mut yiq, frame, [1.0, 1.0]);
                for plane in [&yiq.y, &yiq.i, &yiq.q] {
                    for v in plane.iter() {
                        add(&mut hash, &v.to_bits().to_le_bytes());
                    }
                }
                let mut out = vec![0u8; data.len()];
                let blit = BlitInfo::from_full_frame(w, h, w * pixel_bytes_for::<Rgb, u8>());
                yiq.write_to_strided_buffer::<Rgb, u8, _>(&ctx, &mut out, blit, DeinterlaceMode::Bob, ());
                assert!(out != data);
                add(&mut hash, &out);
            }
            println!("{name} {w}x{h} {hash:016x}");
            add(&mut total, &hash.to_le_bytes());
        }
    }
    println!("total {total:016x}");
}
