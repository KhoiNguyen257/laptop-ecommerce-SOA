/**
 * BỘ KHUNG CẤU HÌNH HÌNH ẢNH LAPTOP
 * Cách dùng: Dán link ảnh ngoài (https://...) vào trường `externalUrl` của từng mã SKU.
 * Nếu để trống "" hoặc link ngoài lỗi tải, web sẽ tự dùng ảnh vector dự phòng ở `localFallback`.
 */
export const LAPTOP_IMAGE_MAP = {
  "LENOVO-TP-X1C-G12": {
    name: "Laptop Lenovo ThinkPad X1 Carbon Gen 12",
    externalUrl: "https://ttcenter.com.vn/uploads/product/pmxyuw3z-1739-thinkpad-x1-carbon-gen-12-core-ultra-7-165u-32gb-512gb-14inch-fhd.jpg", 
    localFallback: "/assets/laptops/thinkpad-x1.svg",
  },
  "LENOVO-LEGION-5-2026": {
    name: "Laptop Lenovo Legion 5 Pro 16IRX9",
    externalUrl: "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcTc7gmEomR7MpkWJ4Af2TYzgkPfTY6K0WPRl_7PAZ4Xqw&s=10",
    localFallback: "/assets/laptops/legion-5-pro.svg",
  },
  "ASUS-TUF-F15-2026": {
    name: "Laptop ASUS TUF Gaming F15 FX507",
    externalUrl: "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcTezChnrFwkabeRPRJBNZuqBPA3ZYKHIjjdABxEPplsmA&s=10",
    localFallback: "/assets/laptops/asus-tuf-f15.svg",
  },
  "DELL-XPS-13-9340": {
    name: "Laptop Dell XPS 13 9340 OLED",
    externalUrl: "https://encrypted-tbn0.gstatic.com/images?q=tbn:ANd9GcRRtcJCJRLdMOiaWa0LfA3B48TUPTBCK7sOkbi8aSRup7nWJypJg1xithur&s=10",
    localFallback: "/assets/laptops/dell-xps-13.svg",
  },
  "APPLE-MBA-M3-13": {
    name: "MacBook Air 13 inch M3 (16GB / 512GB)",
    externalUrl: "https://macone.vn/wp-content/uploads/2024/03/mba13-m3-midnight-gallery1-202402.jpeg",
    localFallback: "/assets/laptops/macbook-air-m3.svg",
  },
  "HP-VICTUS-16-R02": {
    name: "Laptop HP Victus 16 Gaming",
    externalUrl: "https://www.hp.com/content/dam/sites/omen/worldwide/laptops/2023-victus-16-intel/Hero%20Image%201@2x.png",
    localFallback: "/assets/laptops/hp-victus-16.svg",
  },
  "MSI-PRESTIGE-14-AI": {
    name: "Laptop MSI Prestige 14 AI Evo",
    externalUrl: "https://phucanhcdn.com/media/product/57909_laptop_msi_prestige_14_ai_evo_10.jpg",
    localFallback: "/assets/laptops/msi-prestige-14.svg",
  },
  "ACER-SWIFT-GO-14": {
    name: "Laptop Acer Swift Go 14 OLED",
    externalUrl: "https://cdn2.fptshop.com.vn/unsafe/512x0/filters:format(webp):quality(75)/acer_swift_go_14_ai_oled_sfg14_73_silver_01_21c877c302.png",
    localFallback: "/assets/laptops/acer-swift-go.svg",
  },
};

function isValidUrl(url) {
  if (!url || typeof url !== "string") return false;
  const trimmed = url.trim();
  return (
    trimmed.startsWith("https://") ||
    trimmed.startsWith("http://") ||
    trimmed.startsWith("/") ||
    trimmed.startsWith("data:image/")
  );
}

function isPlaceholderUrl(url) {
  const lower = String(url || "").toLowerCase();
  return (
    lower.includes("placehold.co") ||
    lower.includes("via.placeholder.com") ||
    lower.includes("dummyimage.com")
  );
}

/**
 * Thứ tự ưu tiên lấy ảnh:
 * 1. Link ngoài do em dán trong `LAPTOP_IMAGE_MAP[sku].externalUrl`
 * 2. `product.image_url` thật lưu trong MongoDB (nếu không phải ảnh placeholder dạng chữ)
 * 3. Ảnh vector cục bộ `/assets/laptops/...svg`
 */
export function resolveLaptopImage(product) {
  const skuKey = String(product?.sku || "").trim().toUpperCase();
  const entry = LAPTOP_IMAGE_MAP[skuKey] || null;
  const localFallback = entry?.localFallback || "";

  if (entry && isValidUrl(entry.externalUrl)) {
    return { src: entry.externalUrl.trim(), localFallback };
  }

  if (localFallback) {
    return { src: localFallback, localFallback };
  }

  if (isValidUrl(product?.image_url) && !isPlaceholderUrl(product.image_url)) {
    return { src: product.image_url.trim(), localFallback };
  }

  return { src: "", localFallback: "" };
}