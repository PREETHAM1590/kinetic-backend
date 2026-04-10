"use strict";
var __createBinding = (this && this.__createBinding) || (Object.create ? (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    var desc = Object.getOwnPropertyDescriptor(m, k);
    if (!desc || ("get" in desc ? !m.__esModule : desc.writable || desc.configurable)) {
      desc = { enumerable: true, get: function() { return m[k]; } };
    }
    Object.defineProperty(o, k2, desc);
}) : (function(o, m, k, k2) {
    if (k2 === undefined) k2 = k;
    o[k2] = m[k];
}));
var __setModuleDefault = (this && this.__setModuleDefault) || (Object.create ? (function(o, v) {
    Object.defineProperty(o, "default", { enumerable: true, value: v });
}) : function(o, v) {
    o["default"] = v;
});
var __importStar = (this && this.__importStar) || (function () {
    var ownKeys = function(o) {
        ownKeys = Object.getOwnPropertyNames || function (o) {
            var ar = [];
            for (var k in o) if (Object.prototype.hasOwnProperty.call(o, k)) ar[ar.length] = k;
            return ar;
        };
        return ownKeys(o);
    };
    return function (mod) {
        if (mod && mod.__esModule) return mod;
        var result = {};
        if (mod != null) for (var k = ownKeys(mod), i = 0; i < k.length; i++) if (k[i] !== "default") __createBinding(result, mod, k[i]);
        __setModuleDefault(result, mod);
        return result;
    };
})();
Object.defineProperty(exports, "__esModule", { value: true });
exports.IFCT_SEED_DATA = void 0;
exports.lookupIFCT = lookupIFCT;
exports.seedIFCTData = seedIFCTData;
const admin = __importStar(require("firebase-admin"));
// IFCT 2017 seed data for top 50 Indian dishes
exports.IFCT_SEED_DATA = {
    "rice": { calories: 130, protein_g: 2.7, carbs_g: 28.1, fat_g: 0.3, fiber_g: 0.2, portion_size_g: 150 },
    "roti": { calories: 297, protein_g: 7.9, carbs_g: 61.2, fat_g: 0.9, fiber_g: 1.2, portion_size_g: 40 },
    "chapati": { calories: 297, protein_g: 7.9, carbs_g: 61.2, fat_g: 0.9, fiber_g: 1.2, portion_size_g: 40 },
    "dal": { calories: 116, protein_g: 7.5, carbs_g: 19.5, fat_g: 0.6, fiber_g: 3.5, portion_size_g: 150 },
    "idli": { calories: 58, protein_g: 2.0, carbs_g: 11.5, fat_g: 0.3, fiber_g: 0.5, portion_size_g: 50 },
    "dosa": { calories: 168, protein_g: 3.4, carbs_g: 30.1, fat_g: 3.7, fiber_g: 0.8, portion_size_g: 80 },
    "pesarattu": { calories: 170, protein_g: 8.5, carbs_g: 25.0, fat_g: 4.0, fiber_g: 2.0, portion_size_g: 80 },
    "sambar": { calories: 55, protein_g: 3.0, carbs_g: 8.0, fat_g: 1.5, fiber_g: 2.5, portion_size_g: 150 },
    "paneer": { calories: 265, protein_g: 18.3, carbs_g: 1.2, fat_g: 20.8, fiber_g: 0.0, portion_size_g: 100 },
    "chicken curry": { calories: 165, protein_g: 16.0, carbs_g: 4.5, fat_g: 9.5, fiber_g: 0.8, portion_size_g: 200 },
    "fish curry": { calories: 142, protein_g: 14.5, carbs_g: 3.5, fat_g: 7.5, fiber_g: 0.5, portion_size_g: 180 },
    "rajma": { calories: 127, protein_g: 8.7, carbs_g: 22.8, fat_g: 0.5, fiber_g: 6.4, portion_size_g: 150 },
    "chole": { calories: 164, protein_g: 8.9, carbs_g: 27.4, fat_g: 2.6, fiber_g: 7.6, portion_size_g: 150 },
    "biryani": { calories: 200, protein_g: 8.0, carbs_g: 30.5, fat_g: 5.5, fiber_g: 1.0, portion_size_g: 250 },
    "upma": { calories: 132, protein_g: 3.5, carbs_g: 22.0, fat_g: 3.5, fiber_g: 1.5, portion_size_g: 150 },
    "poha": { calories: 130, protein_g: 2.8, carbs_g: 26.5, fat_g: 1.8, fiber_g: 0.9, portion_size_g: 150 },
    "pongal": { calories: 170, protein_g: 5.0, carbs_g: 28.0, fat_g: 4.5, fiber_g: 1.5, portion_size_g: 200 },
    "vada": { calories: 230, protein_g: 7.0, carbs_g: 26.0, fat_g: 11.0, fiber_g: 2.0, portion_size_g: 60 },
    "uttapam": { calories: 180, protein_g: 5.0, carbs_g: 30.0, fat_g: 4.5, fiber_g: 1.5, portion_size_g: 100 },
    "paratha": { calories: 300, protein_g: 7.0, carbs_g: 45.0, fat_g: 10.5, fiber_g: 2.0, portion_size_g: 80 },
    "khichdi": { calories: 115, protein_g: 4.5, carbs_g: 20.5, fat_g: 1.5, fiber_g: 2.0, portion_size_g: 200 },
    "curd rice": { calories: 130, protein_g: 4.5, carbs_g: 22.0, fat_g: 3.0, fiber_g: 0.3, portion_size_g: 200 },
    "egg curry": { calories: 175, protein_g: 12.5, carbs_g: 5.5, fat_g: 12.0, fiber_g: 0.5, portion_size_g: 180 },
    "mutton curry": { calories: 210, protein_g: 18.0, carbs_g: 3.5, fat_g: 14.0, fiber_g: 0.5, portion_size_g: 200 },
    "pulao": { calories: 175, protein_g: 3.5, carbs_g: 32.0, fat_g: 3.5, fiber_g: 0.8, portion_size_g: 200 },
    "aloo sabzi": { calories: 110, protein_g: 2.0, carbs_g: 18.0, fat_g: 3.5, fiber_g: 1.8, portion_size_g: 150 },
    "palak paneer": { calories: 195, protein_g: 10.5, carbs_g: 7.5, fat_g: 14.0, fiber_g: 2.5, portion_size_g: 200 },
    "butter chicken": { calories: 195, protein_g: 16.0, carbs_g: 7.5, fat_g: 11.5, fiber_g: 1.0, portion_size_g: 200 },
    "dal makhani": { calories: 175, protein_g: 9.0, carbs_g: 22.0, fat_g: 6.0, fiber_g: 5.5, portion_size_g: 200 },
    "paneer tikka": { calories: 250, protein_g: 16.0, carbs_g: 6.0, fat_g: 18.0, fiber_g: 1.5, portion_size_g: 150 },
    "masala dosa": { calories: 210, protein_g: 5.5, carbs_g: 32.0, fat_g: 7.5, fiber_g: 2.0, portion_size_g: 150 },
    "puri": { calories: 200, protein_g: 4.0, carbs_g: 28.0, fat_g: 8.0, fiber_g: 0.8, portion_size_g: 40 },
    "bhaji": { calories: 95, protein_g: 2.5, carbs_g: 12.0, fat_g: 4.0, fiber_g: 2.5, portion_size_g: 150 },
    "halwa": { calories: 330, protein_g: 4.5, carbs_g: 50.0, fat_g: 12.5, fiber_g: 1.0, portion_size_g: 100 },
    "laddoo": { calories: 390, protein_g: 7.0, carbs_g: 60.0, fat_g: 15.0, fiber_g: 1.5, portion_size_g: 50 },
    "kheer": { calories: 150, protein_g: 4.0, carbs_g: 25.0, fat_g: 4.0, fiber_g: 0.2, portion_size_g: 150 },
    "sambhar rice": { calories: 145, protein_g: 4.5, carbs_g: 27.0, fat_g: 2.0, fiber_g: 1.5, portion_size_g: 250 },
    "rasam": { calories: 30, protein_g: 1.5, carbs_g: 4.5, fat_g: 0.8, fiber_g: 0.5, portion_size_g: 150 },
    "appam": { calories: 120, protein_g: 2.5, carbs_g: 23.5, fat_g: 1.5, fiber_g: 0.5, portion_size_g: 60 },
    "puttu": { calories: 170, protein_g: 3.5, carbs_g: 35.0, fat_g: 1.5, fiber_g: 0.8, portion_size_g: 100 },
    "fish fry": { calories: 195, protein_g: 20.0, carbs_g: 5.0, fat_g: 11.0, fiber_g: 0.3, portion_size_g: 100 },
    "prawn curry": { calories: 135, protein_g: 15.5, carbs_g: 4.0, fat_g: 6.5, fiber_g: 0.5, portion_size_g: 180 },
    "thayir sadham": { calories: 130, protein_g: 4.5, carbs_g: 22.0, fat_g: 3.0, fiber_g: 0.3, portion_size_g: 200 },
    "bisi bele bath": { calories: 160, protein_g: 5.5, carbs_g: 27.0, fat_g: 4.0, fiber_g: 2.0, portion_size_g: 200 },
    "medu vada": { calories: 225, protein_g: 8.0, carbs_g: 23.5, fat_g: 11.5, fiber_g: 2.5, portion_size_g: 60 },
    "akki roti": { calories: 190, protein_g: 3.5, carbs_g: 38.0, fat_g: 2.5, fiber_g: 1.5, portion_size_g: 80 },
    "dal bati": { calories: 280, protein_g: 9.0, carbs_g: 40.0, fat_g: 10.0, fiber_g: 4.0, portion_size_g: 200 },
    "laal maas": { calories: 240, protein_g: 20.0, carbs_g: 4.0, fat_g: 16.0, fiber_g: 0.5, portion_size_g: 200 },
    "dhokla": { calories: 150, protein_g: 5.5, carbs_g: 28.0, fat_g: 1.5, fiber_g: 1.5, portion_size_g: 100 },
    "thepla": { calories: 165, protein_g: 5.0, carbs_g: 28.0, fat_g: 4.5, fiber_g: 2.0, portion_size_g: 60 }
};
async function lookupIFCT(dish) {
    const db = admin.firestore();
    const key = dish.toLowerCase().trim();
    try {
        const doc = await db.collection("ifct_data").doc(key).get();
        if (doc.exists)
            return doc.data() || null;
    }
    catch (e) {
        // Firestore not available, fall through to seed data
    }
    return exports.IFCT_SEED_DATA[key] || null;
}
async function seedIFCTData() {
    const db = admin.firestore();
    const batch = db.batch();
    for (const [dish, data] of Object.entries(exports.IFCT_SEED_DATA)) {
        const ref = db.collection("ifct_data").doc(dish);
        batch.set(ref, { ...data, dish, source: "IFCT" });
    }
    await batch.commit();
}
//# sourceMappingURL=ifct.js.map