package com.velamusic.packer;

/** A song selected by the user to embed into the watch RPK. */
public final class Song {
    public String title;
    public String artist = "Unknown";
    public String album = "Vela Music";
    public String ext = ".mp3";
    public byte[] data;

    public Song(String title, String ext, byte[] data) {
        this.title = title;
        this.ext = ext;
        this.data = data;
    }
}